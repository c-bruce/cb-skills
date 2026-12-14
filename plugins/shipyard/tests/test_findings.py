"""Unit tests of the pure review findings: merging a reviewer's answer, and the verdict of the open findings."""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard import findings  # noqa: E402

RANGE = {"base_sha": "a" * 40, "head_sha": "b" * 40}


def answer():
    with open(os.path.join(HERE, "fixtures", "inputs", "review.json"), encoding="utf-8") as f:
        return json.load(f)


class FirstRound(unittest.TestCase):
    def test_round_holds_the_answer(self):
        a = answer()
        r = findings.merge(None, a, RANGE)
        self.assertEqual(r["rounds"], [{"n": 1, "range": RANGE, **{k: a[k] for k in findings.ROUND_KEYS}}])

    def test_findings_open_in_round_one(self):
        a = answer()
        r = findings.merge(None, a, RANGE)
        self.assertEqual([f["id"] for f in r["findings"]], [f["id"] for f in a["findings"]])
        for f, raw in zip(r["findings"], a["findings"]):
            self.assertEqual(f, {**raw, "raised_in": 1, "state": "open", "history": [{"round": 1, "state": "open"}]})

    def test_answer_unchanged(self):
        a = answer()
        before = copy.deepcopy(a)
        findings.merge(None, a, RANGE)
        self.assertEqual(a, before)


class Verdict(unittest.TestCase):
    def review(self, *findings, questions=()):
        return {"rounds": [{"n": 1, "questions": list(questions)}],
                "findings": [{"id": f"R{i}", "severity": sev, "state": st} for i, (sev, st) in enumerate(findings, 1)]}

    def test_open_blocking_requests_changes(self):
        self.assertEqual(findings.verdict(self.review(("blocking", "open"))), "changes_requested")

    def test_other_open_findings_or_questions_comment(self):
        self.assertEqual(findings.verdict(self.review(("nit", "open"))), "approve_with_comments")
        self.assertEqual(findings.verdict(self.review(questions=["Which?"])), "approve_with_comments")

    def test_closed_findings_do_not_count(self):
        closed = [("blocking", s) for s in ("fixed", "superseded", "accepted")]
        self.assertEqual(findings.verdict(self.review(*closed)), "approve")


if __name__ == "__main__":
    unittest.main()
