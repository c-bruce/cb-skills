"""sy start-over: its preview, its confirmation and its archives."""
import json, os, unittest

from flow_case import FlowCase, read


class StartOver(FlowCase):
    def start_over(self, *args):
        return json.loads(self.sy("start-over", "--issue", "10", *args))

    def confirm_start_over(self):
        return self.start_over("--confirm", self.start_over()["preview"])

    def test_start_over_refuses_when_the_preview_is_old(self):
        self.start()
        self.commit("feat: C1", "C1")
        def refused(preview):
            head = self.git("rev-parse", "HEAD")
            self.assertIn("changed since that preview",
                          self.sy("start-over", "--issue", "10", "--confirm", preview, ok=False))
            self.assertEqual(self.git("rev-parse", "HEAD"), head)
        preview = self.start_over()["preview"]
        self.commit("feat: C2", "C2", tdd="n/a: glue")  # the same commit to reset to, but more to remove
        refused(preview)
        preview = self.start_over()["preview"]
        self.write("a.txt", "new work\n")
        refused(preview)
        self.assertEqual(read(os.path.join(self.repo, "a.txt")), "new work\n")
        self.confirm_start_over()
        self.assertEqual(self.progress()["next"], "C1")

    def test_start_over_preview(self):
        self.start()
        head = self.git("rev-parse", "HEAD")
        out = self.start_over()
        self.assertTrue(out.pop("preview"))
        self.assertEqual(out, {"to": head, "removes": [], "discards": [], "leaves": [], "archives": ["implement-1.json"]})
        self.implement_and_review()
        self.update_origin_main()
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.write("a.txt", "half done\n")
        self.write("new.txt", "new\n")
        before = self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), sorted(os.listdir(self.d))
        out = self.start_over()
        self.assertEqual(out["to"], head)
        self.assertEqual([c["subject"][:8] for c in out["removes"]], ["feat: C1", "feat: C2", "Merge re"])  # none of the base's
        self.assertEqual((out["discards"], out["leaves"], out["archives"]), (["a.txt"], ["new.txt"], ["implement-1.json", "review-1.json"]))
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), sorted(os.listdir(self.d))), before)

    def test_start_over_names_files_as_they_are(self):
        """A name with a space has no quotes, and a rename gives the new name and the old one."""
        self.write("old name.txt", "text\n")
        self.git("add", ".")
        self.commit("by hand")
        self.start()
        self.git("mv", "old name.txt", "new name.txt")
        self.write("a.txt", "half done\n")
        self.write("not added.txt", "new\n")
        out = self.start_over()
        self.assertEqual(sorted(out["discards"]), ["a.txt", "new name.txt", "old name.txt"])
        self.assertEqual(out["leaves"], ["not added.txt"])

    def test_start_over_names_a_file_that_is_not_utf_8(self):
        """The file is only in the index, because not every file system can hold such a name."""
        self.start()
        name = os.fsdecode(b"caf\xe9.txt")
        self.git("update-index", "--add", "--cacheinfo", f"100644,{self.git('rev-parse', 'HEAD:a.txt')},{name}")
        self.assertEqual(self.start_over()["discards"], [name])

    def test_start_over(self):
        self.git("switch", "-qc", "by-hand")
        self.commit("by hand")
        self.start()
        self.implement_and_review()
        self.update_origin_main()
        self.git("rebase", "-q", "origin/main")
        by_hand = self.git("rev-parse", "HEAD~2")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Go on.")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.write("a.txt", "half done\n")
        self.write("new.txt", "new\n")
        review, implementation, answers = (read(os.path.join(self.d, f"{k}.json"))
                                           for k in ("review", "implement", "answers"))
        self.confirm_start_over()
        self.assertEqual(self.git("rev-parse", "HEAD"), by_hand)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "by hand")
        self.assertEqual(self.git("status", "--porcelain"), "?? new.txt")
        self.assertEqual(self.progress()["next"], "C1")
        self.assertEqual(self.status(), {"plan-commits": "done", "implement": "not_started", "review": "not_started"})
        self.assertIn("Review not started.", read(os.path.join(self.d, "report.html")))
        self.assertEqual(read(os.path.join(self.d, "review-1.json")), review)
        self.assertEqual(read(os.path.join(self.d, "implement-1.json")), implementation)
        self.assertEqual(read(os.path.join(self.d, "answers-1.json")), answers)
        for kind in ("implement", "answers"):
            self.assertFalse(os.path.exists(os.path.join(self.d, f"{kind}.json")))
        # A second start over keeps the first archive.
        os.remove(os.path.join(self.repo, "new.txt"))
        self.implement_and_review()
        self.assertEqual(self.confirm_start_over()["archives"], ["implement-2.json", "review-2.json"])
        self.assertEqual(read(os.path.join(self.d, "review-1.json")), review)

    def test_start_over_removes_a_commit_with_an_id_before_c1(self):
        """The commit to reset to comes from any ID of the issue, not from the first planned commit."""
        self.start()
        head = self.git("rev-parse", "HEAD")
        self.commit("before C1", end="Shipyard-Id: 10-none")
        self.commit("feat: C1", "C1")
        self.assertEqual([c["subject"] for c in self.confirm_start_over()["removes"]], ["before C1", "feat: C1"])
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_start_over_can_be_undone(self):
        """The commits from the reflog match again once the archive is put back."""
        self.start()
        self.commit("feat: C1", "C1")
        before, old_head = self.planned(), self.git("rev-parse", "HEAD")
        self.assertEqual(self.confirm_start_over()["archives"], ["implement-1.json"])
        self.assertEqual(self.progress()["next"], "C1")
        self.git("reset", "-q", "--hard", old_head)
        os.rename(os.path.join(self.d, "implement-1.json"), os.path.join(self.d, "implement.json"))
        self.assertEqual(self.planned(), before)

    def test_archives_share_one_number(self):
        """The first start over has no review, so the second must not archive its review as number 1."""
        self.start()
        self.commit("feat: C1", "C1")
        self.confirm_start_over()
        self.implement_and_review()
        self.assertEqual(self.confirm_start_over()["archives"], ["implement-2.json", "review-2.json"])


if __name__ == "__main__":
    unittest.main()
