"""The full chain, from sy init to a stale review."""
import json, os, unittest

from flow_case import FIX, FlowCase, read


class Flow(FlowCase):
    def test_full_chain(self):
        self.sy("init", "--issue", "10", "--check", "test=make test", "--final-check", "e2e=make e2e")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "PWNED")))
        self.sy("init", "--issue", "10")  # second call does nothing
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10", ok=False)  # no grill yet
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits_uncovered.json"), "--issue", "10", ok=False)
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.sy("approve", "plan-commits", "--issue", "10")
        self.assertTrue(json.loads(read(os.path.join(self.d, "plan-commits.json")))["approved"])
        self.assertEqual(self.status()["implement"], "not_started")
        self.assertEqual(self.progress()["next"], "C1")
        self.commit("feat: C1", "C1", reviewed_by="Jane <j@x>", deviations=[
            {"impact": "minor", "what": "Renamed helper.", "why": "Clearer."},
            {"impact": "flag", "what": "Changed the public API.", "why": "AC2 needs it."}])
        prog = self.progress()
        self.assertEqual(prog["next"], "C2")
        self.assertEqual([x["impact"] for x in prog["commits"][0]["deviations"]], ["minor", "flag"])
        self.assertEqual(prog["commits"][0]["reviewed_by"], "Jane <j@x>")
        self.assertEqual(self.status()["implement"], "in_progress")
        self.sy("packet", "--issue", "10", ok=False)  # C2 has no commit
        # An ID with no entry is an error, and sy progress fails. test_status covers each kind.
        self.commit("bad", end="Shipyard-Id: 10-none")
        self.assertTrue(any("no entry 10-none" in x for x in self.progress(ok=False)["errors"]))
        self.assertIn("run sy progress to see them", self.sy("packet", "--issue", "10", ok=False))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.commit("fix: e2e", fixes=["check e2e"], tdd=None,
                    deviations=[{"impact": "flag", "what": "Fixed the e2e setup for C2.", "why": "e2e failed."}])
        prog = self.progress()
        self.assertIsNone(prog["next"])
        self.assertEqual((prog["extra"][0]["subject"], prog["extra"][0]["fixes_checks"]), ("fix: e2e", ["e2e"]))
        self.assertEqual(self.status()["implement"], "done")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(len(pkt["implementation"]["commits"][0]["deviations"]), 2)
        self.assertEqual(len(pkt["implementation"]["extra"]), 1)
        self.assertEqual([c["id"] for c in pkt["planned_commits"]["commits"]], ["C1", "C2"])
        self.assertNotIn("plan", pkt)
        url = self.sy("render", "--issue", "10").strip()
        self.assertTrue(url.startswith("file:///") and url.endswith("/.shipyard/10/report.html"), url)
        report = read(os.path.join(self.d, "report.html"))
        self.assertIn("Renamed helper.", report)
        self.assertIn("Fixed the e2e setup for C2.", report)
        self.assertIn("Changed the public API.", report)
        self.git("commit", "-q", "--allow-empty", "-m", "moved")
        self.assertIn("HEAD moved during the review",
                      self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10", ok=False))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertIn("review.verdict is not a known key", self.sy("put", "review", os.path.join(FIX, "review_bad_verdict.json"), "--issue", "10", ok=False))
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.assertEqual(self.status(), {"grill": "done", "plan-commits": "done", "implement": "done", "review": "done"})
        rv = json.loads(read(os.path.join(self.d, "review.json")))
        self.assertEqual([r["n"] for r in rv["rounds"]], [1])
        self.assertEqual(rv["rounds"][0]["range"], pkt["range"])
        self.assertEqual({f["state"] for f in rv["findings"]}, {"open"})
        # A second round builds on the first. A fix is a claim that the reviewer checks.
        self.commit("fix: assert the count", fixes=["R1"])
        self.assertEqual(self.progress()["fixed_since_review"], ["R1"])
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual([f["id"] for f in pkt["previous_findings"]], ["R1", "R2"])
        self.assertEqual(set(pkt["previous_findings"][0]),
                         {"id", "severity", "category", "file", "line", "finding", "state", "fix_claims"})
        self.assertEqual([c["subject"] for c in pkt["previous_findings"][0]["fix_claims"]], ["fix: assert the count"])
        self.assertEqual(pkt["previous_findings"][1]["fix_claims"], [])
        again = json.loads(read(os.path.join(FIX, "review.json")))
        again["findings"], again["coverage"][1]["met"] = [], "yes"
        again["previous"] = [{"id": "R1", "state": "open", "by": None, "evidence": "..."}]
        p = os.path.join(self.tmp, "again.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(again, f)
        self.assertIn("missing: R2", self.sy("put", "review", p, "--issue", "10", ok=False))
        again["previous"] = [{"id": "R1", "state": "fixed", "by": None, "evidence": "Asserted."},
                             {"id": "R2", "state": "open", "by": None, "evidence": "Still there."}]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(again, f)
        self.sy("put", "review", p, "--issue", "10")
        rv = json.loads(read(os.path.join(self.d, "review.json")))
        self.assertEqual([r["n"] for r in rv["rounds"]], [1, 2])
        self.assertEqual([(f["id"], f["state"]) for f in rv["findings"]], [("R1", "fixed"), ("R2", "open")])
        self.assertEqual(self.progress()["fixed_since_review"], [])  # round 2 checked the claim
        # Only the user accepts a finding, with a reason; the packet passes the reason on.
        self.sy("resolve", "R2", "--accepted", "--issue", "10", ok=False)
        self.sy("resolve", "R2", "--accepted", "--reason", "A Set is not worth it here.", "--issue", "10")
        self.assertEqual(json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]["state"], "accepted")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual([(f["id"], f["state"], f["reason"]) for f in pkt["previous_findings"]],
                         [("R2", "accepted", "A Set is not worth it here.")])
        self.sy("resolve", "R2", "--reopen", "--issue", "10")
        self.assertEqual(json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]["state"], "open")
        # A changed grill makes the planned commits stale.
        g = json.loads(read(os.path.join(FIX, "grill.json")))
        g["outcome"] = "Changed."
        p = os.path.join(self.tmp, "g2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.assertEqual(self.status()["plan-commits"], "stale")
        self.assertEqual(json.loads(self.sy("status", "--issue", "10"))["plan-commits"]["changed"], ["grill.json"])
        self.assertIn("Stale", read(os.path.join(self.d, "report.html")))
        # A new commit leaves the review stale.
        self.commit("later")
        self.assertEqual(self.status()["review"], "stale")


if __name__ == "__main__":
    unittest.main()
