"""What a review needs, a finding fixed again, and a working tree that changes during a review."""
import json, os, re, shutil, unittest

from flow_case import FIX, HERE, FlowCase, read

REVIEW_SKILL = os.path.join(HERE, "..", "skills", "review", "SKILL.md")


class Review(FlowCase):
    def test_finding_fixed_again(self):
        self.start()
        self.implement_and_review()
        self.commit("fix: both", fixes=["R1", "R2"])
        self.assertEqual(self.progress()["fixed_since_review"], ["R1", "R2"])
        self.sy("packet", "--issue", "10")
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
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual([c["subject"] for c in pkt["previous_findings"][0]["fix_claims"]], ["fix: both", "fix: again"])

    def test_review_needs_grill_and_plan(self):
        """Shipyard reviews a branch against its grill and planned commits; without them sy packet refuses and says why."""
        def refused(name):
            out = self.sy("packet", "--issue", "10", ok=False)
            self.assertIn(f"{name} does not exist", out)
            self.assertIn("against its grill and planned commits", out)
            self.assertIn("general code review", out)
            self.assertNotRegex(out, r"/[a-z]")  # names no skill
        refused("work.json")
        self.sy("init", "--issue", "10", "--check", "test=make test")
        refused("grill.json")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        refused("plan-commits.json")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")  # not approved
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertFalse(pkt["planned_commits"].get("approved"))
        g = json.loads(read(os.path.join(FIX, "grill.json")))
        g["outcome"] = "Changed."
        p = os.path.join(self.tmp, "g2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.assertIn("plan-commits.json is stale", self.sy("packet", "--issue", "10", ok=False))

    def test_tree_changed_during_review(self):
        self.start()
        tracked, untracked = [f"t{i}.txt" for i in range(12)], [f"new/u{i}.txt" for i in range(12)]
        for name in tracked:
            self.write(name, "before\n")
        self.git("add", ".")
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("packet", "--issue", "10")
        os.mkdir(os.path.join(self.repo, "new"))
        for name in tracked + untracked:
            self.write(name, "after\n")
        put = ("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        message, _, lists = self.sy(*put, ok=False).partition("\nChanged:\n")
        self.assertEqual([[line.strip() for line in part.splitlines()] for part in lists.split("Untracked:\n")],
                         [sorted(tracked), sorted(untracked)])
        # The error matches its own row of the review skill's table, which stops.
        table = dict(re.findall(r"^\| (.+?) \| (.+) \|$", read(REVIEW_SKILL), re.M))
        rows = [case for case in table if case.lower() in message]
        self.assertEqual(rows, ["The working tree changed during the review"])
        self.assertRegex(table[rows[0]], "^Tell the user .*and stop")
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


if __name__ == "__main__":
    unittest.main()
