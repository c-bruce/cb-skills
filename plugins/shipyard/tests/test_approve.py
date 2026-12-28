"""The approval of the grill and the planned commits: sy approve sets it, and storing the file again removes it."""
import json, os, unittest

from flow_case import FIX, FlowCase, read


class Approve(FlowCase):
    def approved(self, kind):
        return json.loads(read(os.path.join(self.d, f"{kind}.json")))["approved"]

    def approve(self, kind, ok=True):
        return self.sy("approve", kind, "--issue", "10", ok=ok)

    def put(self, kind):
        self.sy("put", kind, os.path.join(FIX, f"{kind}.json"), "--issue", "10")

    def put_changed_grill(self):
        grill = {**json.loads(read(os.path.join(FIX, "grill.json"))), "outcome": "Changed."}
        path = os.path.join(self.tmp, "changed.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(grill, f)
        self.sy("put", "grill", path, "--issue", "10")

    def test_put_is_not_approved(self):
        self.start()
        self.assertEqual((self.approved("grill"), self.approved("plan-commits")), (False, False))

    def test_put_has_no_approved_option(self):
        self.start()
        planned_commits = os.path.join(FIX, "plan-commits.json")
        self.assertIn("unrecognized arguments: --approved",
                      self.sy("put", "plan-commits", planned_commits, "--issue", "10", "--approved", ok=False))

    def test_refusals(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        for kind in ("grill", "plan-commits"):
            self.assertIn(f"{kind}.json does not exist", self.approve(kind, ok=False))
        self.put("grill")
        self.put("plan-commits")
        self.put_changed_grill()
        self.assertIn("plan-commits.json is stale", self.approve("plan-commits", ok=False))
        self.assertFalse(self.approved("plan-commits"))

    def test_planned_commits_with_unapproved_grill(self):
        self.start()
        self.approve("plan-commits")
        self.assertEqual((self.approved("grill"), self.approved("plan-commits")), (False, True))

    def test_approving_grill_keeps_planned_commits_current(self):
        self.start()
        self.approve("plan-commits")
        self.approve("grill")
        self.assertTrue(self.approved("grill"))
        self.assertEqual(self.status()["plan-commits"], "done")

    def test_storing_again_removes_approval(self):
        self.start()
        for kind in ("grill", "plan-commits"):
            self.approve(kind)
            self.put(kind)
            self.assertFalse(self.approved(kind), kind)

    def test_status_shows_approval(self):
        self.start()
        out = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(out["grill"], {"state": "done", "approved": False})
        self.assertEqual(out["plan-commits"], {"state": "done", "approved": False})
        self.assertEqual(out["implement"], {"state": "not_started"})
        self.approve("grill")
        self.approve("plan-commits")
        out = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(out["grill"], {"state": "done", "approved": True})
        self.assertEqual(out["plan-commits"], {"state": "done", "approved": True})

    def test_changed_grill_makes_planned_commits_stale(self):
        self.start()
        self.approve("plan-commits")
        self.put_changed_grill()
        out = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(out["plan-commits"], {"state": "stale", "approved": False, "changed": ["grill.json"]})
        report = read(os.path.join(self.d, "report.html"))
        self.assertIn("Planned commits not approved.", report)
        self.assertNotIn("Planned commits approved", report)


if __name__ == "__main__":
    unittest.main()
