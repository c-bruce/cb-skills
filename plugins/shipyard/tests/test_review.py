"""What a review needs, its input, a finding fixed again, and a HEAD or a working tree that changes during a review."""
import json, os, re, shutil, unittest

from flow_case import FIX, HERE, FlowCase, read

REVIEWER = os.path.join(HERE, "..", "agents", "reviewer.md")


class Review(FlowCase):
    def assert_reviewer_stops(self, error, row):
        """The error matches exactly this row of the reviewer's table, which stops, and nothing is stored. The reviewer
        reads the error, so it does not say to tell the user."""
        self.assertNotIn("tell the user", error.lower())
        table = dict(re.findall(r"^\| (.+?) \| (.+) \|$", read(REVIEWER), re.M))
        self.assertEqual([case for case in table if case.lower() in error.lower()], [row])
        self.assertRegex(table[row], "^Stop")
        self.assertFalse(os.path.exists(os.path.join(self.d, "review.json")))

    def test_finding_fixed_again(self):
        self.start()
        self.implement_and_review()
        self.commit("fix: both", fixes=["R1", "R2"])
        self.assertEqual(self.progress()["fixed_since_review"], ["R1", "R2"])
        self.sy("input", "review", "--issue", "10")
        answer = {**json.loads(read(os.path.join(FIX, "review.json"))), "findings": [], "previous": [
            {"id": i, "state": state, "by": None, "evidence": "..."} for i, state in (("R1", "open"), ("R2", "fixed"))]}
        p = os.path.join(self.tmp, "round2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(answer, f)
        self.sy("put", "review", p, "--issue", "10")
        self.commit("fix: again", fixes=["R1"])
        prog = self.progress()
        self.assertEqual([c["fixes"] for c in prog["extra"]], [["R1", "R2"], ["R1"]])
        self.assertEqual(len({c["entry"] for c in prog["extra"]}), 2)
        self.assertEqual(prog["fixed_since_review"], ["R1"])
        self.sy("input", "review", "--issue", "10")
        inp = json.loads(read(os.path.join(self.d, "review-input.json")))
        self.assertEqual([c["subject"] for c in inp["previous_findings"][0]["fix_claims"]], ["fix: both", "fix: again"])

    def test_review_needs_plan_commits(self):
        """Shipyard reviews a branch against its specification and planned commits; without them sy input review
        refuses and says why."""
        def refused(name):
            out = self.sy("input", "review", "--issue", "10", ok=False)
            self.assertIn(f"{name} does not exist", out)
            self.assertIn("against its specification and planned commits", out)
            self.assertIn("general code review", out)
            self.assertNotRegex(out, r"/[a-z]")  # names no skill
        refused("work.json")
        self.sy("init", "--issue", "10", "--check", "test=make test")
        refused("plan-commits.json")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")  # not approved
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("input", "review", "--issue", "10")
        inp = json.loads(read(os.path.join(self.d, "review-input.json")))
        draft = json.loads(read(os.path.join(FIX, "plan-commits.json")))
        self.assertEqual((inp["spec"], inp["planned_commits"]), (draft["spec"], draft["commits"]))
        self.assertEqual(inp["progress"], self.progress())
        self.assertEqual(set(inp), {"issue", "checks", "range", "spec", "planned_commits", "previous_findings",
                                    "progress"})

    def test_packet_is_gone(self):
        self.assertIn("invalid choice: 'packet'", self.sy("packet", "--issue", "10", ok=False))

    def test_input_removes_the_old_draft(self):
        """The reviewer's Write tool refuses to replace a file that it has not read."""
        self.start()
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("input", "review", "--issue", "10")  # with no draft
        draft = os.path.join(self.d, "review.draft.json")
        with open(draft, "w", encoding="utf-8") as f:
            f.write("{}")
        path = self.sy("input", "review", "--issue", "10").strip()
        self.assertEqual(os.path.realpath(path), os.path.realpath(os.path.join(self.d, "review-input.json")))
        self.assertFalse(os.path.exists(draft))

    def test_tree_changed_during_review(self):
        self.start()
        tracked, untracked = [f"t{i}.txt" for i in range(12)], [f"new/u{i}.txt" for i in range(12)]
        for name in tracked:
            self.write(name, "before\n")
        self.git("add", ".")
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("input", "review", "--issue", "10")
        os.mkdir(os.path.join(self.repo, "new"))
        for name in tracked + untracked:
            self.write(name, "after\n")
        put = ("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        message, _, lists = self.sy(*put, ok=False).partition("\nChanged:\n")
        self.assertEqual([[line.strip() for line in part.splitlines()] for part in lists.split("Untracked:\n")],
                         [sorted(tracked), sorted(untracked)])
        self.assert_reviewer_stops(message, "The working tree changed during the review")
        # A list with no files is left out.
        self.git("checkout", "--", ".")
        only_untracked = self.sy(*put, ok=False)
        self.assertIn("Untracked:", only_untracked)
        self.assertNotIn("Changed:", only_untracked)
        shutil.rmtree(os.path.join(self.repo, "new"))
        self.write("a.txt", "after\n")
        only_changed = self.sy(*put, ok=False)
        self.assertIn("Changed:", only_changed)
        self.assertNotIn("Untracked:", only_changed)
        # The same draft is stored once the user has cleaned the tree.
        self.git("checkout", "--", ".")
        self.sy(*put)
        self.assertEqual(self.status()["review"], "done")

    def test_head_moved_during_review(self):
        self.start()
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("input", "review", "--issue", "10")
        self.git("commit", "-q", "--allow-empty", "-m", "moved")
        error = self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10", ok=False)
        self.assert_reviewer_stops(error, "HEAD moved during the review")


if __name__ == "__main__":
    unittest.main()
