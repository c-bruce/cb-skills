"""Unit tests for the pure stage file formats in shipyard.schemas."""
import copy, itertools, json, os, sys, unittest
from dataclasses import dataclass, field, fields
from typing import Annotated, Literal, Optional, Union, get_args

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard import ShipyardError  # noqa: E402
from shipyard import findings  # noqa: E402
from shipyard import schemas as s  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "inputs")
RANGE = {"base_sha": "a" * 40, "head_sha": "b" * 40}


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


class Grill(unittest.TestCase):
    def test_valid(self):
        s.validate_grill(fixture("grill.json"))

    def test_rejects(self):
        g = fixture("grill.json")
        for change, error in [(lambda g: g.pop("risks"), "missing: risks"),
                              (lambda g: g.update(decisions=[]), "one or more decisions"),
                              (lambda g: g["decisions"].append(dict(g["decisions"][0])), r"grill\.decisions\[2\]\.id: 'D1' is a duplicate"),
                              (lambda g: g["acceptance"][0].update(id="X1"), r"grill\.acceptance\[0\]\.id: 'X1' does not match"),
                              (lambda g: g["acceptance"][0].pop("test"), r"grill\.acceptance\[0\] is missing: test"),
                              (lambda g: g.update(notes="x"), r"grill\.notes is not a known key")]:
            bad = copy.deepcopy(g)
            change(bad)
            with self.assertRaisesRegex(ShipyardError, error):
                s.validate_grill(bad)


class PlanCommits(unittest.TestCase):
    def setUp(self):
        self.grill, self.planned_commits = fixture("grill.json"), fixture("plan-commits.json")

    def test_valid(self):
        s.validate_plan_commits(self.planned_commits, self.grill)

    def test_uncovered(self):
        with self.assertRaisesRegex(ShipyardError, "no commit covers"):
            s.validate_plan_commits(fixture("plan-commits_uncovered.json"), self.grill)

    def test_rejects(self):
        for change, error in [(lambda p: p["commits"][0].update(tdd="maybe"), r"plan-commits\.commits\[0\]\.tdd: 'maybe' does not match"),
                              (lambda p: p["commits"][0]["decisions"].append("D9"), "unknown ids: D9"),
                              (lambda p: p.update(commits=[]), "one or more commits")]:
            bad = copy.deepcopy(self.planned_commits)
            change(bad)
            with self.assertRaisesRegex(ShipyardError, error):
                s.validate_plan_commits(bad, self.grill)


class Entry(unittest.TestCase):
    """One entry of implement.json."""
    PLANNED = {"planned_commit": "C1", "fixes": [], "tdd": "red-seen", "deviations": [], "reviewed_by": None}
    FIX = {**PLANNED, "planned_commit": None, "fixes": ["R1", "check e2e"]}

    def validate(self, entry):
        review = findings.merge(None, fixture("review.json"), RANGE)
        s.validate_entry(entry, fixture("plan-commits.json"), review, {"e2e"})

    def test_valid(self):
        deviation = {"impact": "flag", "what": "Changed `$API`.\nTwice.", "why": "AC2."}
        for entry in (self.PLANNED, self.FIX, {**self.PLANNED, "deviations": [deviation], "tdd": "n/a: glue"},
                      {**self.FIX, "fixes": ["R1", "R2"]}, {**self.FIX, "fixes": ["check e2e"], "tdd": None}):
            self.validate(entry)

    def test_rejects(self):
        deviation = {"impact": "minor", "what": "Renamed.", "why": "Clearer."}
        for change, error in [({"fixes": ["R1"]}, "either planned_commit or fixes"),
                              ({"planned_commit": None}, "either planned_commit or fixes"),
                              ({"planned_commit": "C9"}, "C9 is not one of the planned commits"),
                              ({"planned_commit": None, "fixes": ["R9"]}, "R9 is neither a finding"),
                              ({"planned_commit": None, "fixes": ["check test"]}, "check test is neither a finding in review.json nor a final check"),
                              ({"planned_commit": None, "fixes": ["R1, R2"]}, r"entry\.fixes\[0\]: .* does not match"),
                              ({"tdd": None}, "tdd may be null only"),
                              ({"planned_commit": None, "fixes": ["check e2e", "R1"], "tdd": None}, "tdd may be null only"),
                              ({"tdd": "green"}, r"entry\.tdd: 'green' does not match"),
                              ({"tdd": "n/a: "}, r"entry\.tdd: .* does not match"),
                              ({"deviations": [{**deviation, "impact": "big"}]}, "must be one of minor, flag"),
                              ({"deviations": [{**deviation, "what": ""}]}, r"deviations\[0\]\.what: .* does not match"),
                              ({"deviations": [{**deviation, "why": " \n"}]}, r"deviations\[0\]\.why: .* does not match")]:
            with self.subTest(change=change), self.assertRaisesRegex(ShipyardError, error):
                self.validate({**self.PLANNED, **change})

    def test_fix_of_a_finding_needs_a_review(self):
        with self.assertRaisesRegex(ShipyardError, "R1 is neither a finding"):
            s.validate_entry(self.FIX, fixture("plan-commits.json"), None, {"e2e"})

    def test_stored_file_holds_nothing_that_git_knows(self):
        entry = {"id": "10-k7f2", **self.PLANNED}
        stored = {"schema": "shipyard/implement@1", "entries": [entry]}
        s.load(s.Implement, stored, "implement")
        self.assertEqual([f.name for f in fields(s.Implement)], ["schema", "entries"])
        self.assertEqual({f.name for f in fields(s.Entry)},
                         {"id", "planned_commit", "fixes", "tdd", "deviations", "reviewed_by"})
        for key in ("sha", "state", "head"):
            with self.assertRaisesRegex(ShipyardError, f"{key} is not a known key"):
                s.load(s.Implement, {**stored, "entries": [{**entry, key: "x"}]}, "implement")
        with self.assertRaisesRegex(ShipyardError, r"entries\[0\]\.id: 'k7f2' does not match"):
            s.load(s.Implement, {**stored, "entries": [{**entry, "id": "k7f2"}]}, "implement")


class Review(unittest.TestCase):
    """The reviewer's answer (validate_review) and the review after the answer is merged (validate_round)."""
    def setUp(self):
        self.grill, self.planned_commits, self.review = fixture("grill.json"), fixture("plan-commits.json"), fixture("review.json")
        self.r1 = findings.merge(None, self.review, RANGE)  # R1 important on AC2, R2 nit, both open

    def check(self, r, error, prior=None):
        with self.assertRaisesRegex(ShipyardError, error):
            s.validate_review(r, self.planned_commits, self.grill, prior)

    def check_round(self, r, error, prior=None):
        with self.assertRaisesRegex(ShipyardError, error):
            s.validate_round(findings.merge(prior, r, RANGE))

    def again(self, **previous):
        """A second-round answer with no new findings, and the given state for R1 and R2."""
        r = copy.deepcopy(self.review)
        r["findings"] = []
        r["previous"] = [{"id": i, "state": st, "by": None, "evidence": "..."} for i, st in previous.items()]
        return r

    def test_valid(self):
        s.validate_review(self.review, self.planned_commits, self.grill)
        s.validate_round(self.r1)

    def test_plan_adherence_required(self):
        """Every review has planned commits, so plan_adherence is never null."""
        self.check({**self.review, "plan_adherence": None}, r"review\.plan_adherence must be str")

    def test_verdict_is_not_in_the_answer(self):
        """The script works out the verdict, so the reviewer's answer has none."""
        self.check(fixture("review_bad_verdict.json"), r"review\.verdict is not a known key")

    def test_coverage(self):
        r = copy.deepcopy(self.review)
        r["coverage"] = r["coverage"][:1]
        self.check(r, "one entry for each criterion")
        del r["coverage"][0]["ac"]
        self.check(r, r"review\.coverage\[0\] is missing: ac")
        r = copy.deepcopy(self.review)
        r["coverage"][0]["met"] = "mostly"
        self.check(r, r"review\.coverage\[0\]\.met must be one of yes, partial, no, not 'mostly'")

    def test_finding_for_each_unmet_criterion(self):
        r = copy.deepcopy(self.review)
        r["findings"][0]["ac"] = None
        self.check_round(r, "AC2 is partial")
        r["coverage"][1]["met"] = "no"
        self.check_round(r, "AC2 is not met")
        r["findings"][0]["ac"] = "AC9"
        self.check(r, "AC9 is not a criterion")

    def test_findings(self):
        r = copy.deepcopy(self.review)
        r["findings"][0]["commit"] = "C9"
        self.check(r, "commit C9 is not one of the planned commits")
        r = copy.deepcopy(self.review)
        r["findings"][0]["id"] = "R1"
        self.check(r, r"review\.findings\[0\]\.id: 'R1' does not match")
        r = copy.deepcopy(self.review)
        r["findings"][1]["id"] = "N1"
        self.check(r, r"review\.findings\[1\]\.id: 'N1' is a duplicate")
        r = copy.deepcopy(self.review)
        r["findings"][0]["severty"] = r["findings"][0].pop("severity")
        self.check(r, r"review\.findings\[0\]\.severty is not a known key")
        r = copy.deepcopy(self.review)
        r["findings"][0]["line"] = True
        self.check(r, r"review\.findings\[0\]\.line must be int, not bool")

    def test_every_open_finding_needs_a_state(self):
        s.validate_review(self.again(R1="open", R2="fixed"), self.planned_commits, self.grill, self.r1)
        self.check(self.again(R1="open"), "previous needs a state.*missing: R2", self.r1)
        self.check(self.again(R1="open", R2="open", R9="fixed"), "R9 is not an open finding", self.r1)
        self.check(self.again(R1="open"), "R1 is not an open finding")

    def test_previous_states(self):
        self.check(self.again(R1="accepted", R2="open"), r"review\.previous\[0\]\.state: only the user can accept a finding", self.r1)
        r = self.again(R1="superseded", R2="open")
        self.check(r, "superseded R1 needs by", self.r1)
        r["previous"][0]["by"] = "N1"
        self.check(r, "previous R1: by N1 is not a new finding", self.r1)

    def test_by_must_be_new_finding_id(self):
        """A by that is not a new finding's ID is a ShipyardError, never a KeyError in findings.merge."""
        r = self.again(R1="superseded", R2="open")
        r["previous"][0]["by"] = "C3"
        self.check(r, r"review\.previous\[0\]\.by: 'C3' does not match \^N", self.r1)
        r = self.again(R1="superseded", R2="open")
        r["previous"][0]["by"] = "N9"
        self.check(r, "previous R1: by N9 is not a new finding", self.r1)

    def test_by_only_for_superseded(self):
        """by names the finding that supersedes this one, so a fixed or open finding has none."""
        r = self.again(R1="fixed", R2="open")
        r["findings"] = copy.deepcopy(self.review["findings"][:1])
        r["previous"][0]["by"] = "N1"
        self.check(r, "previous R1: by is only for superseded; set it to null", self.r1)
        r["previous"][0]["state"] = "open"
        self.check(r, "previous R1: by is only for superseded; set it to null", self.r1)

    def test_merge_never_crashes_on_a_valid_answer(self):
        """Over every cross-reference a second-round answer can make, validate_review rejects the answer with a
        ShipyardError, or merge and validate_round run without raising anything else. Exactly the answers that list
        R1 and R2 alone, with by only on a superseded one and naming the new N1, reach merge."""
        r2 = findings.merge(self.r1, dict(self.again(R1="open", R2="open"), findings=self.review["findings"][:1]), RANGE)
        prior = findings.resolve(r2, "R3", "accepted", "Fine as it is.")  # R1, R2 open; R3 accepted
        entries = [None] + [(state, by) for state in get_args(s.ReviewerState) for by in (None, "N1", "N9")]
        unlisted = [None, ("open", None)]  # R3 and R9 are not open, so any entry for them is rejected
        merged = set()
        for new in ([], self.review["findings"][:1]):
            for picks in itertools.product(entries, entries, unlisted, unlisted):
                r = self.again()
                r["findings"] = copy.deepcopy(new)
                r["previous"] = [{"id": i, "state": e[0], "by": e[1], "evidence": "..."}
                                 for i, e in zip(("R1", "R2", "R3", "R9"), picks) if e]
                try:
                    s.validate_review(r, self.planned_commits, self.grill, prior)
                except ShipyardError:
                    continue
                try:
                    s.validate_round(findings.merge(prior, r, RANGE))
                except ShipyardError:
                    pass
                merged.add((len(new), *picks))
        ok = {0: [("open", None), ("fixed", None)], 1: [("open", None), ("fixed", None), ("superseded", "N1")]}
        self.assertEqual(merged, {(n, a, b, None, None) for n, states in ok.items() for a in states for b in states})

    def test_round_counts_earlier_open_findings(self):
        """AC2 is partial: R1 from round 1 still covers it while it is open, but not once it is fixed."""
        s.validate_round(findings.merge(self.r1, self.again(R1="open", R2="open"), RANGE))
        self.check_round(self.again(R1="fixed", R2="open"), "AC2 is partial", self.r1)

    def test_accepted_finding_covers_its_criterion(self):
        r1 = findings.resolve(self.r1, "R1", "accepted", "Weaker test is fine.")
        s.validate_round(findings.merge(r1, self.again(R2="open"), RANGE))
        self.check(self.again(R1="open", R2="open"), "R1 is not an open finding", r1)


@dataclass
class Inner:
    id: s.NId
    severity: Literal["blocking", "nit"]
    line: Optional[int]


@dataclass
class Outer:
    name: str
    items: list[Inner]
    when: Literal["commit", "final"] = "commit"


class Loader(unittest.TestCase):
    def ok(self):
        return {"name": "x", "items": [{"id": "N1", "severity": "nit", "line": 3}, {"id": "N2", "severity": "nit", "line": None}]}

    def bad(self, change, error):
        data = self.ok()
        change(data)
        with self.assertRaisesRegex(ShipyardError, error):
            s.load(Outer, data, "outer")

    def test_valid_data_comes_back_unchanged(self):
        data = self.ok()
        self.assertIs(s.load(Outer, data, "outer"), data)
        self.assertEqual(data, self.ok())

    def test_unknown_key(self):
        self.bad(lambda d: d["items"][1].update(severty="nit"), r"^outer\.items\[1\]\.severty is not a known key$")
        self.bad(lambda d: d.update(extra=1), r"^outer\.extra is not a known key$")

    def test_missing_key(self):
        self.bad(lambda d: d["items"][0].pop("line"), r"^outer\.items\[0\] is missing: line$")
        self.bad(lambda d: d.pop("name"), r"^outer is missing: name$")

    def test_default_lets_a_key_be_left_out(self):
        s.load(Outer, self.ok(), "outer")
        self.bad(lambda d: d.update(when="sometimes"), r"^outer\.when must be one of commit, final, not 'sometimes'$")

    def test_wrong_type(self):
        self.bad(lambda d: d.update(name=1), r"^outer\.name must be str, not int$")
        self.bad(lambda d: d.update(items={}), r"^outer\.items must be a list$")
        self.bad(lambda d: d["items"].append("N3"), r"^outer\.items\[2\] must be an object$")
        self.bad(lambda d: d["items"][0].update(line="3"), r"^outer\.items\[0\]\.line must be int, not str$")
        with self.assertRaisesRegex(ShipyardError, r"^outer must be an object$"):
            s.load(Outer, [], "outer")

    def test_wrong_literal(self):
        self.bad(lambda d: d["items"][0].update(severity="major"),
                 r"^outer\.items\[0\]\.severity must be one of blocking, nit, not 'major'$")

    def test_bad_id(self):
        self.bad(lambda d: d["items"][1].update(id="C3"), r"^outer\.items\[1\]\.id: 'C3' does not match \^N\\d\+\$$")
        self.bad(lambda d: d["items"][1].update(id=3), r"^outer\.items\[1\]\.id must be str, not int$")
        self.bad(lambda d: d["items"][1].update(id="N2\n"), r"^outer\.items\[1\]\.id: 'N2\\n' does not match")

    def test_bool_is_not_int(self):
        self.bad(lambda d: d["items"][0].update(line=True), r"^outer\.items\[0\]\.line must be int, not bool$")

    def test_optional_takes_null_or_its_type(self):
        self.bad(lambda d: d.update(name=None), r"^outer\.name must be str, not NoneType$")
        self.bad(lambda d: d["items"][1].update(line=1.5), r"line must be int, not float$")

    def test_unsupported_type_forms_fail_loudly(self):
        """A format that uses a type form the loader cannot check is a programming error, whatever the data."""
        for tp, data in ((Union[int, str], "x"), (Union[int, str, None], None), (dict[str, str], {"a": "b"}),
                         (Annotated[str, "not a Match"], "x")):
            with self.assertRaisesRegex(TypeError, "schemas.load does not support"):
                s.load(tp, data, "x")


class Formats(unittest.TestCase):
    """The dataclass for each file format."""
    def test_drafts_load(self):
        s.load(s.GrillDraft, fixture("grill.json"), "grill")
        s.load(s.PlanCommitsDraft, fixture("plan-commits.json"), "plan-commits")
        s.load(s.ReviewAnswer, fixture("review.json"), "review")
        s.load(s.Config, {"checks": [{"name": "e2e", "cmd": "make e2e", "when": "final"}, {"name": "t", "cmd": "x"}]},
               ".shipyard.json")
        s.load(s.Config, {}, ".shipyard.json")

    def test_stored_review_loads(self):
        r1 = findings.resolve(findings.merge(None, fixture("review.json"), RANGE), "R2", "accepted", "Fine.")
        s.load(s.Review, {"schema": "shipyard/review@1", **r1}, "review")

    def test_tdd(self):
        planned_commits = fixture("plan-commits.json")
        for tdd in ("maybe", "n/a:", "expected ", "expected\n"):
            planned_commits["commits"][0]["tdd"] = tdd
            with self.assertRaisesRegex(ShipyardError, r"plan-commits\.commits\[0\]\.tdd: .* does not match"):
                s.load(s.PlanCommitsDraft, planned_commits, "plan-commits")


class OldKeys(unittest.TestCase):
    def test_old_plan_keys_are_rejected(self):
        """A draft with a key from before 1.11.0 names that key in the error."""
        entry = {"plan": "C1", **Entry.PLANNED}
        review = {**fixture("review.json"), "plan_fidelity": "Good."}
        for kind, draft, key in [(s.EntryDraft, entry, "plan"), (s.ReviewAnswer, review, "plan_fidelity")]:
            with self.subTest(key=key), self.assertRaisesRegex(ShipyardError, rf"\.{key} is not a known key"):
                s.load(kind, draft, "draft")


class Templates(unittest.TestCase):
    def test_generated_from_dataclasses(self):
        self.assertEqual(s.TEMPLATES, {"grill": s.template(s.GrillDraft), "plan-commits": s.template(s.PlanCommitsDraft),
                                       "implement": s.template(s.EntryDraft),
                                       "review": s.template(s.ReviewAnswer)})
        self.assertEqual(s.template(Outer), {"name": "...", "items": [{"id": "...", "severity": "blocking | nit", "line": "..."}],
                                             "when": "commit | final"})

    def test_field_metadata_gives_the_template_text(self):
        @dataclass
        class WithText:
            id: s.NId = field(metadata=s.text("N1"))
            lines: list[int] = field(default_factory=list, metadata=s.text([0]))
        self.assertEqual(s.template(WithText), {"id": "N1", "lines": [0]})

    def test_matches_golden(self):
        """`sy template <kind>` prints what tests/golden/template-<kind>.json holds, byte for byte."""
        for kind in ("grill", "plan-commits", "implement", "review"):
            with open(os.path.join(HERE, "golden", f"template-{kind}.json"), encoding="utf-8") as f:
                self.assertEqual(json.dumps(s.TEMPLATES[kind], indent=2) + "\n", f.read(), kind)


class Values(unittest.TestCase):
    def test_parse_checks(self):
        self.assertEqual(s.parse_checks(["test= make test "], "commit"), [{"name": "test", "cmd": "make test", "when": "commit"}])
        for bad in ("test", "bad name=x", "test="):
            with self.assertRaises(ShipyardError):
                s.parse_checks([bad], "commit")

    def test_validate_config(self):
        self.assertEqual(s.validate_config({"checks": [{"name": "e2e", "cmd": "make e2e", "when": "final"}]}),
                         [{"name": "e2e", "cmd": "make e2e", "when": "final"}])
        with self.assertRaisesRegex(ShipyardError, r"^\.shipyard\.json\.protect is not a known key$"):
            s.validate_config({"checks": [], "protect": []})
        self.assertEqual(s.validate_config({}), [])
        with self.assertRaisesRegex(ShipyardError, r"^\.shipyard\.json\.checks\[0\]\.when must be one of commit, final"):
            s.validate_config({"checks": [{"name": "x", "cmd": "y", "when": "sometimes"}]})

    def test_slug_and_url(self):
        self.assertEqual(s.slug("Tracker throws $(touch PWNED) on @octocat formats"), "tracker-throws-touch-pwned-on-octocat-fo")
        self.assertEqual(s.slug("!!!"), "issue")
        self.assertEqual(s.safe_url("https://github.com/o/r/issues/1"), "https://github.com/o/r/issues/1")
        self.assertIsNone(s.safe_url("javascript:alert(1)"))


if __name__ == "__main__":
    unittest.main()
