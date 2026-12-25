"""Unit tests for the pure progress matching and stage states in shipyard.status."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard.git import parse_log  # noqa: E402
from shipyard.status import match_entries, match_progress, stages  # noqa: E402

with open(os.path.join(HERE, "fixtures", "inputs", "plan.json"), encoding="utf-8") as f:
    PLAN = json.load(f)  # C1 then C2


def commit(n, *trailers, subject=None, parents=()):
    t = {}
    for line in trailers:
        k, _, v = line.partition(": ")
        t.setdefault(k.lower(), []).append(v)
    return {"sha": f"{n:040x}", "parents": [f"{p:040x}" for p in parents], "subject": subject or f"commit {n}",
            "trailers": t}


C1 = commit(1, "Plan: C1", "TDD: red-seen")


class Progress(unittest.TestCase):
    def test_no_plan(self):
        self.assertEqual(match_progress(None, [commit(1)], "h"),
                         {"head": "h", "next": None, "commits": [], "extra": [], "merges": [], "errors": [],
                          "fixed_since_review": []})

    def test_next(self):
        self.assertEqual(match_progress(PLAN, [], "h")["next"], "C1")
        p = match_progress(PLAN, [C1], "h")
        self.assertEqual((p["next"], p["errors"]), ("C2", []))
        p = match_progress(PLAN, [C1, commit(2, "Plan: C2", "TDD: n/a: glue")], "h")
        self.assertIsNone(p["next"])

    def test_record(self):
        c = commit(1, "Plan: C1", "TDD: red-seen", "Reviewed-by: Jane <j@x>",
                   "Deviation: minor: Renamed helper. Why: Clearer.", "Deviation: flag: Changed the API. Why: AC2.")
        got = match_progress(PLAN, [c], "h")["commits"][0]
        self.assertEqual(got["reviewed_by"], "Jane <j@x>")
        self.assertEqual([d["impact"] for d in got["deviations"]], ["minor", "flag"])

    def test_extra(self):
        fix = commit(3, "Deviation: minor: Fixed e2e for C1. Why: e2e failed.", subject="fix: e2e")
        p = match_progress(PLAN, [C1, fix], "h")
        self.assertEqual(p["extra"][0]["subject"], "fix: e2e")
        self.assertEqual(p["errors"], [])

    def test_fixes(self):
        planned = commit(1, "Plan: C1", "TDD: red-seen", "Fixes: R2")
        fix = commit(3, "Deviation: minor: Asserted the count. Why: review.", "Fixes: R1", "Fixes: R3", subject="fix: R1")
        p = match_progress(PLAN, [planned, fix], "h")
        self.assertEqual((p["commits"][0]["fixes"], p["extra"][0]["fixes"]), (["R2"], ["R1", "R3"]))
        self.assertEqual(p["errors"], [])

    def test_fix_commit_needs_no_deviation(self):
        fix = commit(3, "Refs: #2", "Fixes: R1", subject="fix: R1")
        p = match_progress(PLAN, [C1, fix], "h")
        self.assertEqual(p["errors"], [])
        self.assertEqual(p["extra"][0]["fixes"], ["R1"])

    def test_fix_commit_tdd(self):
        p = match_progress(PLAN, [C1, commit(3, "Fixes: R1", "TDD: red-seen"), commit(4, "Fixes: R2")], "h")
        self.assertEqual(([x["tdd"] for x in p["extra"]], p["errors"]), (["red-seen", None], []))
        errors = match_progress(PLAN, [C1, commit(3, "Fixes: R1", "TDD: maybe")], "h")["errors"]
        self.assertTrue(any("TDD: trailer" in x for x in errors), errors)

    def test_fix_check(self):
        """A commit that makes a failed final check pass names the check; it is not a fixed finding."""
        fix = commit(3, "Fixes: check e2e", subject="fix: e2e")
        p = match_progress(PLAN, [C1, fix], "h", reviewed=C1["sha"], final_checks={"e2e"})
        self.assertEqual(p["errors"], [])
        self.assertEqual((p["extra"][0]["fixes"], p["extra"][0]["fixes_checks"]), ([], ["e2e"]))
        self.assertEqual(p["fixed_since_review"], [])

    def test_fixed_since_review(self):
        """Only the Fixes: claims after the commit that the latest review round ended at count."""
        before, at, after = commit(3, "Fixes: R1"), commit(4, "Fixes: R2"), commit(5, "Fixes: R3", "Fixes: R1")
        commits = [C1, before, at, after]
        self.assertEqual(match_progress(PLAN, commits, "h", reviewed=at["sha"])["fixed_since_review"], ["R3", "R1"])
        self.assertEqual(match_progress(PLAN, commits, "h", reviewed=after["sha"])["fixed_since_review"], [])
        self.assertEqual(match_progress(PLAN, commits, "h")["fixed_since_review"], [])  # no review yet
        self.assertEqual(match_progress(PLAN, commits, "h", reviewed="f" * 40)["fixed_since_review"], [])  # not on the branch

    def test_merges(self):
        """A merge from the base needs no trailer: the commit that it merges is not in the branch's own commits."""
        base = commit(3, parents=(1, 99), subject="Merge main")
        p = match_progress(PLAN, [C1, base, commit(4, "Fixes: R1", parents=(3,))], "h", reviewed=base["sha"])
        self.assertEqual((p["errors"], p["merges"]), ([], [{"sha": base["sha"], "subject": "Merge main"}]))
        self.assertEqual([x["fixes"] for x in p["extra"]], [["R1"]])
        self.assertEqual(p["fixed_since_review"], ["R1"])  # the review ended at the merge
        # With a trailer of its own, it is recorded as any other commit.
        noted = commit(3, "Deviation: flag: Kept our API. Why: conflict.", parents=(1, 99))
        p = match_progress(PLAN, [C1, noted], "h")
        self.assertEqual((p["merges"], len(p["extra"]), p["errors"]), ([], 1, []))
        # A merge of another branch has that branch's commits in the range.
        other = commit(2, "Deviation: minor: Helper. Why: x.")
        p = match_progress(PLAN, [C1, other, commit(3, parents=(1, 2))], "h")
        self.assertEqual((p["merges"], len(p["errors"])), ([], 1))
        self.assertIn("no Plan: trailer", p["errors"][0])

    def test_errors(self):
        for commits, error in [([commit(2, "Plan: C2", "TDD: red-seen")], "out of plan order"),
                               ([C1, commit(2, "Plan: C9", "TDD: red-seen")], "not in the plan"),
                               ([C1, commit(2, "Plan: C1", "TDD: red-seen")], "already has commit"),
                               ([commit(1, "Plan: C1")], "TDD: trailer"),
                               ([commit(1, "Plan: C1", "Plan: C2", "TDD: red-seen")], "more than one Plan:"),
                               ([commit(1, "Plan: C1", "TDD: red-seen", "Deviation: big")], "Deviation: trailer must"),
                               ([commit(1)], "no Plan: trailer"),
                               ([commit(1, "Refs: #2")], "no Plan: trailer"),
                               ([commit(1, "Plan: C1", "TDD: red-seen", "Fixes: R2, R3")], "Fixes: trailer must"),
                               ([C1, commit(2, "Fixes: check unit")], "not a final check"),
                               ([C1, commit(2, "Fixes: check nope")], "not a final check"),
                               ([commit(1, "Plan: C1", "TDD: red-seen", "Fixes: check e2e")], "planned commit")]:
            errors = match_progress(PLAN, commits, "h", final_checks={"e2e"})["errors"]
            self.assertTrue(any(error in x for x in errors), (error, errors))


def entry(eid, plan=None, fixes=(), **more):
    return {"id": eid, "plan": plan, "fixes": list(fixes), "tdd": "red-seen", "deviations": [], "reviewed_by": None,
            **more}


def with_ids(n, *ids, parents=()):
    return {"sha": f"{n:040x}", "parents": [f"{p:040x}" for p in parents], "subject": f"commit {n}", "ids": list(ids)}


E1, E2 = entry("10-c1", "C1"), entry("10-c2", "C2")
FIRST, SECOND = with_ids(1, "10-c1"), with_ids(2, "10-c2")


def match(commits, *fixes, plan=PLAN, reviewed=None):
    return match_entries(10, plan, [E1, E2, *fixes], commits, "h", reviewed)


class Entries(unittest.TestCase):
    """Commits matched to the entries of issue 10."""
    def test_no_plan(self):
        self.assertEqual(match([with_ids(1)], plan=None),
                         {"head": "h", "next": None, "commits": [], "extra": [], "by_hand": [], "merges": [],
                          "errors": [], "fixed_since_review": []})

    def test_next(self):
        """An entry with no commit leaves its plan commit as next."""
        self.assertEqual([match(commits)["next"] for commits in ([], [FIRST], [FIRST, SECOND])], ["C1", "C2", None])

    def test_record(self):
        deviations = [{"impact": "flag", "what": "Changed the API.", "why": "AC2."}]
        e1 = entry("10-c1", "C1", tdd="n/a: glue", deviations=deviations, reviewed_by="Jane <j@x>")
        p = match_entries(10, PLAN, [e1], [FIRST], "h")
        self.assertEqual(p["commits"], [
            {"id": "C1", "sha": FIRST["sha"], "subject": "commit 1", "entry": "10-c1", "tdd": "n/a: glue",
             "deviations": deviations, "reviewed_by": "Jane <j@x>"}, {"id": "C2", "sha": None}])

    def test_fixes(self):
        p = match([FIRST, with_ids(3, "10-f1")], entry("10-f1", fixes=["R1", "check e2e", "R3"]))
        self.assertEqual(p["extra"], [{"sha": f"{3:040x}", "subject": "commit 3", "entry": "10-f1", "tdd": "red-seen",
                                       "deviations": [], "reviewed_by": None, "fixes": ["R1", "R3"],
                                       "fixes_checks": ["e2e"]}])
        self.assertEqual((p["errors"], p["next"]), ([], "C2"))

    def test_fixed_since_review(self):
        """Only the fixes after the commit that the latest review round ended at count."""
        fixes = [entry("10-f1", fixes=["R1"]), entry("10-f2", fixes=["R2", "check e2e"]),
                 entry("10-f3", fixes=["R3", "R1"])]
        before, at, after = (with_ids(n, f"10-f{n - 2}") for n in (3, 4, 5))
        commits = [FIRST, before, at, after]
        for reviewed, fixed in [(before["sha"], ["R2", "R3", "R1"]), (at["sha"], ["R3", "R1"]), (after["sha"], []),
                                (None, []), ("f" * 40, [])]:  # no review yet, and one that is not on the branch
            self.assertEqual(match(commits, *fixes, reviewed=reviewed)["fixed_since_review"], fixed)

    def test_by_hand(self):
        """No ID, or only one of another issue."""
        p = match([FIRST, with_ids(3), with_ids(4, "11-c1")])
        self.assertEqual(p["by_hand"], [{"sha": f"{n:040x}", "subject": f"commit {n}"} for n in (3, 4)])
        self.assertEqual((p["errors"], p["extra"], p["next"]), ([], [], "C2"))

    def test_squash(self):
        p = match([with_ids(1, "10-c1", "10-c2", "10-f1", "11-zz")], entry("10-f1", fixes=["R1"]))
        self.assertEqual({c["sha"] for c in p["commits"] + p["extra"]}, {FIRST["sha"]})
        self.assertEqual((len(p["extra"]), p["errors"], p["by_hand"], p["next"]), (1, [], [], None))

    def test_merges(self):
        """A merge from the base is one whose merged commit is not in the branch's own commits."""
        base = with_ids(3, parents=(1, 99))
        p = match([FIRST, base, with_ids(4, "10-f1", parents=(3,))], entry("10-f1", fixes=["R1"]), reviewed=base["sha"])
        self.assertEqual((p["errors"], p["merges"], p["by_hand"]), ([], [{"sha": base["sha"], "subject": "commit 3"}], []))
        self.assertEqual(p["fixed_since_review"], ["R1"])  # the review ended at the merge
        p = match([FIRST, with_ids(2, "10-c2", parents=(1, 99))])
        self.assertEqual((p["merges"], p["next"]), ([], None))
        p = match([FIRST, with_ids(2), with_ids(3, parents=(1, 2))])  # a merge of another branch
        self.assertEqual((p["merges"], len(p["by_hand"])), ([], 2))

    def test_errors(self):
        at = lambda n: f"{n:040x}"[:7] + f" 'commit {n}'"
        for commits, error in [([FIRST, with_ids(2, "10-zz")], f"{at(2)}: implementation.json has no entry 10-zz"),
                               ([FIRST, with_ids(2, "10-c1")], f"{at(1)} and {at(2)} both have the ID 10-c1"),
                               ([FIRST, with_ids(2, "10-again")], f"{at(2)}: C1 already has commit {FIRST['sha'][:7]}"),
                               ([SECOND, FIRST], f"{at(2)}: C2 is out of plan order; the next commit in the plan is C1"),
                               ([FIRST, with_ids(2, "10-old")], f"{at(2)}: C9 is not in the plan")]:
            with self.subTest(error=error):
                p = match(commits, entry("10-again", "C1"), entry("10-old", "C9"))
                self.assertEqual(p["errors"][0], error)
                self.assertEqual(p["by_hand"], [])


def logged(sha, parents="", subject="s", trailers="", message=""):
    """One commit as git log prints it with LOG_FORMAT."""
    return "\0".join((sha, parents, subject, trailers, message, "\n"))


class Log(unittest.TestCase):
    def test_parse_log(self):
        text = (logged("a" * 40, "c" * 40 + " " + "d" * 40, "feat: C1", "Plan: C1\nTDD: red-seen\nDeviation: minor: x Why: y\n",
                       "feat: C1\n\nShipyard-Id: 10-aaaa\n")
                + logged("b" * 40, subject="fix: \x1f e2e \x1e", message="fix: \x1f e2e \x1e\n"))
        self.assertEqual(parse_log(text), [
            {"sha": "a" * 40, "parents": ["c" * 40, "d" * 40], "subject": "feat: C1",
             "trailers": {"plan": ["C1"], "tdd": ["red-seen"], "deviation": ["minor: x Why: y"]}, "ids": ["10-aaaa"]},
            {"sha": "b" * 40, "parents": [], "subject": "fix: \x1f e2e \x1e", "trailers": {}, "ids": []}])
        self.assertEqual(parse_log(""), [])

    def test_trailer_keys_ignore_case(self):
        self.assertEqual(parse_log(logged("c" * 40, trailers="REVIEWED-BY: Jane <j@x>"))[0]["trailers"],
                         {"reviewed-by": ["Jane <j@x>"]})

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


GRILL = {"decisions": [{}], "acceptance": []}
REVIEW = {"rounds": [{"n": 1, "range": {"head_sha": "h"}, "questions": []}], "findings": []}


def states(plan=PLAN, plan_stale=False, review=None, stop=None, commits=()):
    prog = match_progress(plan, list(commits), "h")
    return {k: st for k, _, st, _ in stages(GRILL, plan, plan_stale, review, stop, prog)}


class Stages(unittest.TestCase):
    def test_implement(self):
        self.assertEqual(states()["implement"], "not_started")
        self.assertEqual(states(commits=[C1])["implement"], "in_progress")
        self.assertEqual(states(commits=[C1, commit(2, "Plan: C2", "TDD: n/a: glue")])["implement"], "done")
        self.assertEqual(states(stop={"reason": "x"}, commits=[C1])["implement"], "stopped")

    def test_stale(self):
        self.assertEqual(states(plan_stale=True)["plan"], "stale")
        self.assertEqual(states(review=REVIEW)["review"], "done")
        self.assertEqual(states(review={**REVIEW, "rounds": [{**REVIEW["rounds"][0], "range": {"head_sha": "old"}}]})["review"], "stale")

    def test_nothing_yet(self):
        self.assertEqual(states(plan=None), {"grill": "done", "plan": "not_started", "implement": "not_started",
                                             "review": "not_started"})


if __name__ == "__main__":
    unittest.main()
