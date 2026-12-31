"""sy input, sy put and sy approve for plan-commits."""
import json, os, unittest

from flow_case import FIX, FlowCase, read


class PlanCommits(FlowCase):
    def setUp(self):
        super().setUp()
        self.fixture = json.loads(read(os.path.join(FIX, "plan-commits.json")))

    def write_draft(self, **draft):
        with open(os.path.join(self.d, "plan-commits.draft.json"), "w", encoding="utf-8") as f:
            json.dump(draft, f)

    def input(self, *args, ok=True):
        """What sy input plan-commits writes, or its error."""
        out = self.sy("input", "plan-commits", "--issue", "10", *args, ok=ok).strip()
        return json.loads(read(out)) if ok else out

    def test_input(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        work = json.loads(read(os.path.join(self.d, "work.json")))
        spec, commits = self.fixture["spec"], self.fixture["commits"]
        drafted = {**spec, "outcome": "From the draft."}

        def check(choice, spec, planned_commits):
            with self.subTest(choice=choice):
                self.assertEqual(self.input(*(["--choice", choice] if choice else [])),
                                 {"issue": work["issue"], "checks": work["checks"], "spec": spec,
                                  "planned_commits": planned_commits})
        check(None, None, None)  # a first run
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        check("continue", spec, commits)
        check("plan_again", spec, None)
        check("new_grill", None, None)
        self.write_draft(spec=drafted)  # it comes before the stored file, which still has commits
        check("continue", drafted, None)
        self.write_draft(spec=drafted, commits=commits[:1])
        check("continue", drafted, commits[:1])
        check("plan_again", drafted, None)
        before = read(os.path.join(self.d, "plan-commits.draft.json"))
        check("new_grill", None, None)
        self.assertEqual(read(os.path.join(self.d, "plan-commits.draft.json")), before)

    def test_input_refuses(self):
        self.assertIn("work.json does not exist", self.input(ok=False))
        self.sy("init", "--issue", "10", "--check", "test=make test")
        for choice in ("continue", "plan_again", "new_grill"):
            with self.subTest(choice=choice):
                self.assertIn(f"{choice} is not a choice now", self.input("--choice", choice, ok=False))
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.sy("approve", "plan-commits", "--issue", "10")
        self.assertIn("the user must choose how to go on: plan_again, new_grill, not_now", self.input(ok=False))
        self.assertIn("continue is not a choice now", self.input("--choice", "continue", ok=False))
        self.assertIn("invalid choice: 'not_now'", self.input("--choice", "not_now", ok=False))
        self.assertFalse(os.path.exists(os.path.join(self.d, "plan-commits-input.json")))

    def test_approve(self):
        approve = ("approve", "plan-commits", "--issue", "10")
        self.assertIn("work.json does not exist", self.sy(*approve, ok=False))
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.assertIn("plan-commits.json does not exist", self.sy(*approve, ok=False))
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        stored = json.loads(read(os.path.join(self.d, "plan-commits.json")))
        for _ in range(2):  # it can be approved already
            self.sy(*approve)
            self.assertEqual(json.loads(read(os.path.join(self.d, "plan-commits.json"))), {**stored, "approved": True})
        self.assertIn("The user approved the specification", read(os.path.join(self.d, "report.html")))

    def test_put_removes_approval(self):
        put = ("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.sy("init", "--issue", "10", "--check", "test=make test")
        for _ in range(2):  # a first time, then over an approved file
            self.sy(*put)
            self.assertIs(json.loads(read(os.path.join(self.d, "plan-commits.json")))["approved"], False)
            self.sy("approve", "plan-commits", "--issue", "10")
        self.assertIn("unrecognized arguments: --approved", self.sy(*put, "--approved", ok=False))


if __name__ == "__main__":
    unittest.main()
