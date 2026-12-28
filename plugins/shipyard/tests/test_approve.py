"""The approval of the grill and the plan: sy approve sets it, and storing the file again removes it."""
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
        self.assertEqual((self.approved("grill"), self.approved("plan")), (False, False))

    def test_refusals(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        for kind in ("grill", "plan"):
            self.assertIn(f"{kind}.json does not exist", self.approve(kind, ok=False))
        self.put("grill")
        self.put("plan")
        self.put_changed_grill()
        self.assertIn("plan.json is stale", self.approve("plan", ok=False))
        self.assertFalse(self.approved("plan"))

    def test_planned_commits_with_unapproved_grill(self):
        self.start()
        self.approve("plan")
        self.assertEqual((self.approved("grill"), self.approved("plan")), (False, True))

    def test_approving_grill_keeps_planned_commits_current(self):
        self.start()
        self.approve("plan")
        self.approve("grill")
        self.assertTrue(self.approved("grill"))
        self.assertEqual(self.status()["plan"], "done")

    def test_storing_again_removes_approval(self):
        self.start()
        for kind in ("grill", "plan"):
            self.approve(kind)
            self.put(kind)
            self.assertFalse(self.approved(kind), kind)


if __name__ == "__main__":
    unittest.main()
