"""Unit tests for the pure stage file formats in shipyard.schemas."""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard import ShipyardError  # noqa: E402
from shipyard import schemas as s  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "inputs")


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
                              (lambda g: g["decisions"].append(dict(g["decisions"][0])), "duplicate id 'D1'"),
                              (lambda g: g["acceptance"][0].update(id="X1"), "bad or duplicate id 'X1'"),
                              (lambda g: g["acceptance"][0].pop("test"), "criterion AC1 is missing: test")]:
            bad = copy.deepcopy(g)
            change(bad)
            with self.assertRaisesRegex(ShipyardError, error):
                s.validate_grill(bad)


class Plan(unittest.TestCase):
    def setUp(self):
        self.grill, self.plan = fixture("grill.json"), fixture("plan.json")

    def test_valid(self):
        s.validate_plan(self.plan, self.grill)

    def test_uncovered(self):
        with self.assertRaisesRegex(ShipyardError, "no commit covers"):
            s.validate_plan(fixture("plan_uncovered.json"), self.grill)

    def test_rejects(self):
        for change, error in [(lambda p: p["commits"][0].update(tdd="maybe"), "tdd must be expected"),
                              (lambda p: p["commits"][0]["decisions"].append("D9"), "unknown ids: D9"),
                              (lambda p: p.update(commits=[]), "one or more commits")]:
            bad = copy.deepcopy(self.plan)
            change(bad)
            with self.assertRaisesRegex(ShipyardError, error):
                s.validate_plan(bad, self.grill)


class Review(unittest.TestCase):
    def setUp(self):
        self.grill, self.plan, self.review = fixture("grill.json"), fixture("plan.json"), fixture("review.json")

    def check(self, r, error):
        with self.assertRaisesRegex(ShipyardError, error):
            s.validate_review(r, self.plan, self.grill)

    def test_valid(self):
        s.validate_review(self.review, self.plan, self.grill)
        s.validate_review(fixture("review_no_plan.json"), None, None)

    def test_bad_verdict(self):
        self.check(fixture("review_bad_verdict.json"), "verdict")

    def test_coverage(self):
        r = copy.deepcopy(self.review)
        r["coverage"] = r["coverage"][:1]
        self.check(r, "one entry for each criterion")
        del r["coverage"][0]["ac"]
        self.check(r, "each coverage entry needs an ac")
        r = copy.deepcopy(self.review)
        r["coverage"][0]["met"] = "mostly"
        self.check(r, "met must be yes, partial or no")

    def test_finding_for_each_unmet_criterion(self):
        r = copy.deepcopy(self.review)
        r["findings"][0]["ac"] = None
        self.check(r, "AC2 is partial")
        r["coverage"][1]["met"] = "no"
        self.check(r, "AC2 is not met")
        r["findings"][0]["ac"] = "AC9"
        self.check(r, "AC9 is not a criterion")

    def test_findings(self):
        r = copy.deepcopy(self.review)
        r["findings"][0]["commit"] = "C9"
        self.check(r, "commit C9 is not in the plan")
        r = copy.deepcopy(self.review)
        r["findings"][0]["severity"] = "blocking"
        self.check(r, "needs verdict changes_requested")


class Values(unittest.TestCase):
    def test_parse_checks(self):
        self.assertEqual(s.parse_checks(["test= make test "], "commit"), [{"name": "test", "cmd": "make test", "when": "commit"}])
        for bad in ("test", "bad name=x", "test="):
            with self.assertRaises(ShipyardError):
                s.parse_checks([bad], "commit")

    def test_validate_config(self):
        self.assertEqual(s.validate_config({"checks": [{"name": "e2e", "cmd": "make e2e", "when": "final"}]}),
                         [{"name": "e2e", "cmd": "make e2e", "when": "final"}])
        with self.assertRaisesRegex(ShipyardError, "only have the key checks"):
            s.validate_config({"checks": [], "protect": []})
        with self.assertRaisesRegex(ShipyardError, "each check needs"):
            s.validate_config({"checks": [{"name": "x", "cmd": "y", "when": "sometimes"}]})

    def test_parse_deviation(self):
        self.assertEqual(s.parse_deviation("flag: Changed the API. Why: AC2 needs it."),
                         {"impact": "flag", "what": "Changed the API.", "why": "AC2 needs it."})
        self.assertIsNone(s.parse_deviation("big change"))
        self.assertIsNone(s.parse_deviation("major: x Why: y"))

    def test_valid_tdd(self):
        self.assertTrue(s.valid_tdd("red-seen"))
        self.assertTrue(s.valid_tdd("n/a: glue"))
        self.assertFalse(s.valid_tdd("n/a:"))
        self.assertFalse(s.valid_tdd("green"))

    def test_slug_and_url(self):
        self.assertEqual(s.slug("Tracker throws $(touch PWNED) on @octocat formats"), "tracker-throws-touch-pwned-on-octocat-fo")
        self.assertEqual(s.slug("!!!"), "issue")
        self.assertEqual(s.safe_url("https://github.com/o/r/issues/1"), "https://github.com/o/r/issues/1")
        self.assertIsNone(s.safe_url("javascript:alert(1)"))


if __name__ == "__main__":
    unittest.main()
