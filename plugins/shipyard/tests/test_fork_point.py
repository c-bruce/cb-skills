"""The fork point after rebases and merges, and offline."""
import json, os, unittest

from flow_case import FlowCase, read


class ForkPoint(FlowCase):
    def review_range(self):
        """The files that the range in a new review input changes."""
        self.sy("input", "review", "--issue", "10")
        rng = json.loads(read(os.path.join(self.d, "review-input.json")))["range"]
        return self.git("diff", "--name-only", rng["base_sha"], rng["head_sha"]).splitlines()

    def test_rebase_onto_updated_base(self):
        self.start()
        self.implement_and_review()
        before = self.planned()
        self.update_origin_main()
        self.git("rebase", "-q", "origin/main")
        self.assertEqual(self.planned(), before)
        self.assertEqual(self.progress()["extra"], [])
        self.assertEqual(self.status()["review"], "stale")
        self.assertEqual(self.review_range(), ["a.txt"])

    def test_merge_from_updated_base(self):
        self.start()
        self.implement_and_review()
        before = self.planned()
        self.update_origin_main()
        self.git("merge", "-q", "--no-edit", "origin/main")
        merge = {"sha": self.git("rev-parse", "HEAD"), "subject": self.git("log", "-1", "--format=%s")}
        self.assertEqual(self.planned(), before)
        prog = self.progress()
        self.assertEqual((prog["merges"], prog["extra"]), ([merge], []))
        self.assertEqual(self.status()["review"], "stale")
        self.assertEqual(self.review_range(), ["a.txt"])
        inp = json.loads(read(os.path.join(self.d, "review-input.json")))
        self.assertEqual(inp["implementation"]["merges"], [merge])

    def test_branch_merged_into_base(self):
        """As after a pull request is merged and fetched: the base then contains HEAD."""
        self.start()
        self.assertEqual(self.progress()["next"], "C1")  # no commits yet, so the base contains HEAD here too
        self.implement_and_review()
        before, base_sha, branch = self.planned(), self.progress()["base_sha"], self.git("branch", "--show-current")
        self.commit_on_main()
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-edit", branch)
        self.write("later.txt", "later\n")
        self.git("add", "later.txt")
        self.git("commit", "-qm", "later work")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", branch)
        self.assertEqual(self.planned(), before)
        self.assertEqual(self.progress()["base_sha"], base_sha)
        self.assertEqual(self.status()["review"], "done")

    def test_no_commits_after_back_merge_on_base(self):
        """A git pull that merges on main makes origin's commits the second parent. That merge did not merge the issue."""
        self.write("other.txt", "other\n")
        self.git("add", "other.txt")
        self.git("commit", "-qm", "for another issue", "-m", "Shipyard-Id: 11-aaaa")
        self.git("push", "-q", "origin", "main")
        self.start()  # the issue branch starts at origin/main
        head = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("reset", "-q", "--hard", "main~1")
        self.commit("not pushed yet")
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.git("switch", "-q", "-")
        prog = self.progress()
        self.assertEqual((prog["base_sha"], prog["next"], prog["extra"]), (head, "C1", []))

    def test_fork_point_offline_from_local_base(self):
        self.start()
        self.commit("feat: C1", "C1")
        self.commit_on_main()
        self.git("remote", "set-url", "origin", os.path.join(self.tmp, "gone.git"))
        self.git("rebase", "-q", "main")
        prog = self.progress()
        self.assertEqual(prog["base_sha"], self.git("rev-parse", "main"))
        self.assertEqual(prog["next"], "C2")


if __name__ == "__main__":
    unittest.main()
