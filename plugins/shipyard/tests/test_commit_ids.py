"""How sy progress matches commits to their entries by the ID line."""
import json, os, unittest

from flow_case import FlowCase, read


class CommitIds(FlowCase):
    def recorded(self):
        """What sy progress gives for the planned commits, without what git can change."""
        return [{k: v for k, v in c.items() if k not in ("sha", "subject")} for c in self.progress()["commits"]]

    def test_commit_by_hand(self):
        self.start()
        self.commit("by hand")
        by_hand = [{"sha": self.git("rev-parse", "HEAD"), "subject": "by hand"}]
        prog = self.progress()
        self.assertEqual((prog["by_hand"], prog["extra"], prog["next"]), (by_hand, [], "C1"))
        self.assertEqual(self.status()["implement"], "not_started")
        self.implement_and_review()
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(pkt["implementation"]["by_hand"], by_hand)
        self.assertIn("By hand", read(os.path.join(self.d, "report.html")))

    def test_text_after_the_id_line(self):
        self.start()
        self.commit("feat: C1", "C1", end="\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        self.commit("feat: C2", "C2", end="\n\n# Conflicts:\n#\ta.txt")
        self.assertIn("# Conflicts:", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.planned(), [("C1", "feat: C1"), ("C2", "feat: C2")])

    def test_rewritten_commits_keep_their_entries(self):
        self.start()
        self.commit("feat: C1", "C1", deviations=[{"impact": "minor", "what": "Renamed.", "why": "Clearer."}])
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        before, stored = self.recorded(), read(os.path.join(self.d, "implement.json"))
        def rewritten(change):
            old = [c["sha"] for c in self.progress()["commits"]]
            change()
            new = [c["sha"] for c in self.progress()["commits"]]
            self.assertNotEqual(old[1], new[1])
            self.assertEqual(self.recorded(), before)
            self.assertEqual(read(os.path.join(self.d, "implement.json")), stored)
        def amend():
            self.write("a.txt", "amended\n")
            self.git("commit", "-qa", "--amend", "--no-edit")
        def reword():
            self.git("commit", "-q", "--amend", "-m", f"New words\n\nShipyard-Id: {before[1]['entry']}\n\nThe end.")
        def rebase():
            self.update_origin_main()
            self.git("rebase", "-q", "origin/main")
        for change in (amend, reword, rebase):
            with self.subTest(change=change.__name__):
                rewritten(change)

    def test_squash(self):
        self.start()
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2")
        both = self.git("log", "--reverse", "-2", "--format=%B")
        self.git("reset", "-q", "--soft", "HEAD~2")
        self.git("commit", "-qm", both)
        prog = self.progress()
        self.assertEqual([c["sha"] for c in prog["commits"]], [self.git("rev-parse", "HEAD")] * 2)
        self.assertEqual([c["entry"] for c in prog["commits"]], [e["id"] for e in self.entries()])


if __name__ == "__main__":
    unittest.main()
