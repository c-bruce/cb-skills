"""Unit tests of the pure review findings: merging a reviewer's answer, and the verdict of the open findings."""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from shipyard import ShipyardError, findings  # noqa: E402

RANGE = {"base_sha": "a" * 40, "head_sha": "b" * 40}
RANGE2 = {"base_sha": "a" * 40, "head_sha": "c" * 40}


def answer():
    with open(os.path.join(HERE, "fixtures", "inputs", "review.json"), encoding="utf-8") as f:
        return json.load(f)


class FirstRound(unittest.TestCase):
    def test_round_holds_the_answer(self):
        a = answer()
        r = findings.merge(None, a, RANGE)
        self.assertEqual(r["rounds"], [{"n": 1, "range": RANGE, "verdict": "approve_with_comments",
                                        **{k: a[k] for k in findings.ROUND_KEYS}}])

    def test_findings_open_in_round_one(self):
        a = answer()
        r = findings.merge(None, a, RANGE)
        self.assertEqual([f["id"] for f in r["findings"]], ["R1", "R2"])
        for f, raw, i in zip(r["findings"], a["findings"], ("R1", "R2")):
            self.assertEqual(f, {**raw, "id": i, "raised_in": 1, "state": "open", "history": [{"round": 1, "state": "open"}]})

    def test_merge_sets_round_verdict(self):
        """The round's verdict is the one the findings give: R1 is important and open."""
        self.assertEqual(findings.merge(None, answer(), RANGE)["rounds"][0]["verdict"], "approve_with_comments")
        a = answer()
        a["findings"][0]["severity"] = "blocking"
        self.assertEqual(findings.merge(None, a, RANGE)["rounds"][0]["verdict"], "changes_requested")

    def test_answer_unchanged(self):
        a = answer()
        before = copy.deepcopy(a)
        findings.merge(None, a, RANGE)
        self.assertEqual(a, before)


class Choose(unittest.TestCase):
    def test_choose(self):
        """The findings to fix keep the review's order. Each other one is skipped once, with its reason."""
        states = {"R1": "open", "R2": "fixed", "R3": "open", "R4": "superseded", "R5": "accepted", "R6": "open"}
        review = {"findings": [{"id": i, "state": state} for i, state in states.items()]}
        chosen, skipped = findings.choose(review, ["R6", "R9", "R1", "R2", "R3", "R4", "R5", "R9"], ["R3"])
        self.assertEqual([f["id"] for f in chosen], ["R1", "R6"])
        self.assertEqual([(s["id"], s["reason"]) for s in skipped],
                         [("R9", "it is not in the review"), ("R2", "it is fixed"),
                          ("R3", "a commit since the review already fixes it"), ("R4", "it is superseded"),
                          ("R5", "it is accepted")])


class ReReview(unittest.TestCase):
    def setUp(self):
        self.r1 = findings.merge(None, answer(), RANGE)  # R1 important, R2 nit, both open

    def second(self, previous, new=(), questions=()):
        a = answer()
        a["findings"], a["previous"] = [dict(a["findings"][0], id=f"N{i}") for i in range(1, len(new) + 1)], previous
        a["questions"] = list(questions)
        return findings.merge(self.r1, a, RANGE2)

    def test_round_appended(self):
        r2 = self.second([{"id": "R1", "state": "open"}, {"id": "R2", "state": "open"}])
        self.assertEqual([r["n"] for r in r2["rounds"]], [1, 2])
        self.assertEqual(r2["rounds"][0], self.r1["rounds"][0])
        self.assertEqual(r2["rounds"][1]["range"], RANGE2)

    def test_round_verdict_after_rereview(self):
        closed = [{"id": "R1", "state": "fixed"}, {"id": "R2", "state": "fixed"}]
        self.assertEqual(self.second(closed)["rounds"][1]["verdict"], "approve")
        self.assertEqual(self.second(closed, questions=["Which?"])["rounds"][1]["verdict"], "approve_with_comments")
        self.assertEqual(self.r1["rounds"][0]["verdict"], "approve_with_comments")

    def test_new_findings_continue_ids(self):
        r2 = self.second([{"id": "R1", "state": "open"}, {"id": "R2", "state": "open"}], new=["N1", "N2"])
        self.assertEqual([f["id"] for f in r2["findings"]], ["R1", "R2", "R3", "R4"])
        self.assertEqual([f["raised_in"] for f in r2["findings"]], [1, 1, 2, 2])

    def test_states_and_history(self):
        r2 = self.second([{"id": "R1", "state": "fixed", "evidence": "The count is asserted."},
                          {"id": "R2", "state": "superseded", "by": "N1", "evidence": "N1 covers it."}], new=["N1"])
        r1, r2_, r3 = r2["findings"]
        self.assertEqual((r1["state"], r2_["state"], r3["state"]), ("fixed", "superseded", "open"))
        self.assertEqual(r1["history"][-1], {"round": 2, "state": "fixed", "note": "The count is asserted."})
        self.assertEqual(r2_["history"][-1], {"round": 2, "state": "superseded", "by": "R3", "note": "N1 covers it."})

    def test_still_open_adds_no_history(self):
        r2 = self.second([{"id": "R1", "state": "open", "evidence": "Still there."}, {"id": "R2", "state": "open"}])
        self.assertEqual([len(f["history"]) for f in r2["findings"]], [1, 1])

    def test_stored_unchanged(self):
        before = copy.deepcopy(self.r1)
        self.second([{"id": "R1", "state": "fixed"}, {"id": "R2", "state": "open"}], new=["N1"])
        self.assertEqual(self.r1, before)


class Resolve(unittest.TestCase):
    def setUp(self):
        self.r1 = findings.merge(None, answer(), RANGE)  # R1, R2 open

    def test_accept_open_finding(self):
        r = findings.resolve(self.r1, "R1", "accepted", "An engine test is overkill.")
        f = r["findings"][0]
        self.assertEqual(f["state"], "accepted")
        self.assertEqual(f["history"][-1], {"by": "user", "state": "accepted", "note": "An engine test is overkill."})
        self.assertEqual(self.r1["findings"][0]["state"], "open")

    def test_accept_needs_reason_and_open_finding(self):
        with self.assertRaisesRegex(ShipyardError, "needs a reason"):
            findings.resolve(self.r1, "R1", "accepted", " ")
        with self.assertRaisesRegex(ShipyardError, "no finding R9"):
            findings.resolve(self.r1, "R9", "accepted", "Why.")
        r = findings.resolve(self.r1, "R1", "accepted", "Why.")
        with self.assertRaisesRegex(ShipyardError, "R1 is accepted, not open"):
            findings.resolve(r, "R1", "accepted", "Why.")

    def test_reopen_accepted_finding(self):
        r = findings.resolve(findings.resolve(self.r1, "R1", "accepted", "Why."), "R1", "open", None)
        self.assertEqual(r["findings"][0]["state"], "open")
        self.assertEqual(r["findings"][0]["history"][-1], {"by": "user", "state": "open", "note": None})
        with self.assertRaisesRegex(ShipyardError, "R2 is open, not accepted"):
            findings.resolve(self.r1, "R2", "open", None)

    def test_accepted_reason(self):
        r = findings.resolve(self.r1, "R1", "accepted", "Why.")
        self.assertEqual(findings.reason(r["findings"][0]), "Why.")
        self.assertIsNone(findings.reason(r["findings"][1]))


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
