"""Unit tests for the pure progress matching and stage states in shipyard.status."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard.git import parse_log  # noqa: E402
from shipyard.status import match_entries, stages  # noqa: E402

with open(os.path.join(HERE, "fixtures", "inputs", "plan-commits.json"), encoding="utf-8") as f:
    PLANNED_COMMITS = json.load(f)  # C1 then C2


def entry(eid, planned_commit=None, fixes=(), **more):
    return {"id": eid, "planned_commit": planned_commit, "fixes": list(fixes), "tdd": "red-seen", "deviations": [], "reviewed_by": None,
            **more}


def commit(n, *ids, parents=()):
    return {"sha": f"{n:040x}", "parents": [f"{p:040x}" for p in parents], "subject": f"commit {n}", "ids": list(ids)}


E1, E2 = entry("10-c1", "C1"), entry("10-c2", "C2")
FIRST, SECOND = commit(1, "10-c1"), commit(2, "10-c2")


def match(commits, *fixes, planned_commits=PLANNED_COMMITS, reviewed=None):
    return match_entries(10, planned_commits, [E1, E2, *fixes], commits, "h", reviewed)


class Entries(unittest.TestCase):
    """Commits matched to the entries of issue 10."""
    def test_no_plan(self):
        self.assertEqual(match([commit(1)], planned_commits=None),
                         {"head": "h", "next": None, "commits": [], "extra": [], "by_hand": [], "merges": [],
                          "errors": [], "fixed_since_review": []})

    def test_next(self):
        """An entry with no commit leaves its planned commit as next."""
        self.assertEqual([match(commits)["next"] for commits in ([], [FIRST], [FIRST, SECOND])], ["C1", "C2", None])

    def test_record(self):
        deviations = [{"impact": "flag", "what": "Changed the API.", "why": "AC2."}]
        e1 = entry("10-c1", "C1", tdd="n/a: glue", deviations=deviations, reviewed_by="Jane <j@x>")
        p = match_entries(10, PLANNED_COMMITS, [e1], [FIRST], "h")
        self.assertEqual(p["commits"], [
            {"id": "C1", "sha": FIRST["sha"], "subject": "commit 1", "entry": "10-c1", "tdd": "n/a: glue",
             "deviations": deviations, "reviewed_by": "Jane <j@x>"}, {"id": "C2", "sha": None}])

    def test_fixes(self):
        p = match([FIRST, commit(3, "10-f1")], entry("10-f1", fixes=["R1", "check e2e", "R3"]))
        self.assertEqual(p["extra"], [{"sha": f"{3:040x}", "subject": "commit 3", "entry": "10-f1", "tdd": "red-seen",
                                       "deviations": [], "reviewed_by": None, "fixes": ["R1", "R3"],
                                       "fixes_checks": ["e2e"]}])
        self.assertEqual((p["errors"], p["next"]), ([], "C2"))

    def test_fixed_since_review(self):
        """Only the fixes after the commit that the latest review round ended at count."""
        fixes = [entry("10-f1", fixes=["R1"]), entry("10-f2", fixes=["R2", "check e2e"]),
                 entry("10-f3", fixes=["R3", "R1"])]
        before, at, after = (commit(n, f"10-f{n - 2}") for n in (3, 4, 5))
        commits = [FIRST, before, at, after]
        for reviewed, fixed in [(before["sha"], ["R2", "R3", "R1"]), (at["sha"], ["R3", "R1"]), (after["sha"], []),
                                (None, []), ("f" * 40, [])]:  # no review yet, and one that is not on the branch
            self.assertEqual(match(commits, *fixes, reviewed=reviewed)["fixed_since_review"], fixed)

    def test_by_hand(self):
        """No ID, or only one of another issue."""
        p = match([FIRST, commit(3), commit(4, "11-c1")])
        self.assertEqual(p["by_hand"], [{"sha": f"{n:040x}", "subject": f"commit {n}"} for n in (3, 4)])
        self.assertEqual((p["errors"], p["extra"], p["next"]), ([], [], "C2"))

    def test_squash(self):
        p = match([commit(1, "10-c1", "10-c2", "10-f1", "11-zz")], entry("10-f1", fixes=["R1"]))
        self.assertEqual({c["sha"] for c in p["commits"] + p["extra"]}, {FIRST["sha"]})
        self.assertEqual((len(p["extra"]), p["errors"], p["by_hand"], p["next"]), (1, [], [], None))

    def test_merges(self):
        """A merge from the base is one whose merged commit is not in the branch's own commits."""
        base = commit(3, parents=(1, 99))
        p = match([FIRST, base, commit(4, "10-f1", parents=(3,))], entry("10-f1", fixes=["R1"]), reviewed=base["sha"])
        self.assertEqual((p["errors"], p["merges"], p["by_hand"]), ([], [{"sha": base["sha"], "subject": "commit 3"}], []))
        self.assertEqual(p["fixed_since_review"], ["R1"])  # the review ended at the merge
        p = match([FIRST, commit(2, "10-c2", parents=(1, 99))])
        self.assertEqual((p["merges"], p["next"]), ([], None))
        p = match([FIRST, commit(2), commit(3, parents=(1, 2))])  # a merge of another branch
        self.assertEqual((p["merges"], len(p["by_hand"])), ([], 2))

    def test_errors(self):
        at = lambda n: f"{n:040x}"[:7] + f" 'commit {n}'"
        for commits, error in [([FIRST, commit(2, "10-zz")], f"{at(2)}: implement.json has no entry 10-zz"),
                               ([FIRST, commit(2, "10-c1")], f"{at(1)} and {at(2)} both have the ID 10-c1"),
                               ([FIRST, commit(2, "10-again")], f"{at(2)}: C1 already has commit {FIRST['sha'][:7]}"),
                               ([SECOND, FIRST], f"{at(2)}: C2 is out of order; the next planned commit is C1"),
                               ([FIRST, commit(2, "10-old")], f"{at(2)}: C9 is not one of the planned commits")]:
            with self.subTest(error=error):
                p = match(commits, entry("10-again", "C1"), entry("10-old", "C9"))
                self.assertEqual(p["errors"][0], error)
                self.assertEqual(p["by_hand"], [])


def logged(sha, parents="", subject="s", message=""):
    """One commit as git log prints it with LOG_FORMAT."""
    return "\0".join((sha, parents, subject, message, "\n"))


class Log(unittest.TestCase):
    def test_parse_log(self):
        text = (logged("a" * 40, "c" * 40 + " " + "d" * 40, "feat: C1", "feat: C1\n\nShipyard-Id: 10-aaaa\n")
                + logged("b" * 40, subject="fix: \x1f e2e \x1e", message="fix: \x1f e2e \x1e\n"))
        self.assertEqual(parse_log(text), [
            {"sha": "a" * 40, "parents": ["c" * 40, "d" * 40], "subject": "feat: C1",
             "ids": ["10-aaaa"]},
            {"sha": "b" * 40, "parents": [], "subject": "fix: \x1f e2e \x1e", "ids": []}])
        self.assertEqual(parse_log(""), [])

    def test_ids(self):
        """An ID is a whole line anywhere in the message, whatever comes after it."""
        line = "Shipyard-Id: 10-aaaa"
        for message, ids in [(f"s\n\n{line}\n\nCo-Authored-By: C <c@x>\n", ["10-aaaa"]),
                             (f"s\n\n{line}\n\n# Conflicts:\n#\ta.txt\n", ["10-aaaa"]),
                             (f"s\n\nText.\n{line}  \nMore text.\n", ["10-aaaa"]),
                             (f"s\n\nShipyard-Id: 10-bbbb\n\nt\n\n{line}\n{line}\n", ["10-bbbb", "10-aaaa"]),
                             ("s\n\nShipyard-Id: 10-Typo!\n", ["10-Typo!"]),  # sy progress reports it
                             (f"s\n\n    {line}\n", []),
                             (f"s\n\nThe line {line}\n", []),
                             (f"s\n\n{line} is the ID.\n", [])]:
            with self.subTest(message=message):
                self.assertEqual(parse_log(logged("c" * 40, message=message))[0]["ids"], ids)


GRILL = {"decisions": [{}], "acceptance": [], "approved": True}
REVIEW = {"rounds": [{"n": 1, "range": {"head_sha": "h"}, "questions": []}], "findings": []}


def states(planned_commits=PLANNED_COMMITS, planned_stale=False, review=None, stop=None, commits=()):
    prog = match(commits, planned_commits=planned_commits)
    return {k: st for k, _, st, _, _ in stages(GRILL, planned_commits, planned_stale, review, stop, prog)}


class Stages(unittest.TestCase):
    def test_implement(self):
        self.assertEqual(states()["implement"], "not_started")
        self.assertEqual(states(commits=[FIRST])["implement"], "in_progress")
        self.assertEqual(states(commits=[FIRST, SECOND])["implement"], "done")
        self.assertEqual(states(stop={"reason": "x"}, commits=[FIRST])["implement"], "stopped")

    def test_stale(self):
        self.assertEqual(states(planned_stale=True)["plan-commits"], "stale")
        self.assertEqual(states(review=REVIEW)["review"], "done")
        self.assertEqual(states(review={**REVIEW, "rounds": [{**REVIEW["rounds"][0], "range": {"head_sha": "old"}}]})["review"], "stale")

    def test_approval(self):
        def shown(grill=GRILL, planned_commits=PLANNED_COMMITS, planned_stale=False):
            """The detail and the approval of the grill and the planned commits."""
            prog = match([], planned_commits=planned_commits)
            return [s[3:] for s in stages(grill, planned_commits, planned_stale, None, None, prog)[:2]]
        approved = {**PLANNED_COMMITS, "approved": True}
        self.assertEqual(shown(planned_commits=approved), [("1 decisions, approved", True), ("2 commits, approved", True)])
        not_approved = {**PLANNED_COMMITS, "approved": False}
        self.assertEqual(shown(grill={**GRILL, "approved": False}, planned_commits=not_approved),
                         [("1 decisions, not approved", False), ("2 commits, not approved", False)])
        self.assertEqual(shown(planned_commits=approved, planned_stale=True)[1], ("2 commits, not approved", False))
        self.assertEqual(shown(grill=None, planned_commits=None), [("", False), ("", False)])

    def test_nothing_yet(self):
        self.assertEqual(states(planned_commits=None), {"grill": "done", "plan-commits": "not_started", "implement": "not_started",
                                             "review": "not_started"})


if __name__ == "__main__":
    unittest.main()
