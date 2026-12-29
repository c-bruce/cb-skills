"""Bad or old stage files, bad config and a dirty working tree."""
import json, os, unittest

from flow_case import FIX, FlowCase, read


class BadInput(FlowCase):
    def test_bad_stage_file_on_read(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        p = os.path.join(self.d, "plan-commits.json")
        stored = json.loads(read(p))
        stored["spec"]["decisions"][0]["id"] = 5
        with open(p, "w", encoding="utf-8") as f:
            json.dump(stored, f)
        self.assertIn("plan-commits.json.spec.decisions[0].id must be str, not int", self.sy("status", "--issue", "10", ok=False))
        with open(p, "w", encoding="utf-8") as f:
            json.dump([], f)
        self.assertIn("plan-commits.json must be an object", self.sy("status", "--issue", "10", ok=False))

    def test_work_file_from_older_version(self):
        self.start()
        p = os.path.join(self.d, "work.json")
        work = json.loads(read(p))
        with open(p, "w", encoding="utf-8") as f:
            json.dump({**work, "base_sha": "a" * 40}, f)
        self.assertIn("run sy init --issue 10 --force with a --check or --final-check option for each check in it",
                      self.sy("status", "--issue", "10", ok=False))
        self.sy("init", "--issue", "10", "--force", "--check", "test=make test")
        self.assertEqual(json.loads(read(p)), work)
        self.assertEqual(self.status()["plan-commits"], "done")

    def test_bad_config_and_dirty_tree(self):
        self.write(".shipyard.json", json.dumps({"checks": [], "protect": []}))
        self.git("add", ".")
        self.git("commit", "-qm", "cfg")
        self.assertIn(".shipyard.json.protect is not a known key", self.sy("init", "--issue", "10", ok=False))
        self.write(".shipyard.json", json.dumps({"checks": [{"name": "test", "cmd": "make test"}]}))
        self.assertIn("not clean", self.sy("init", "--issue", "10", ok=False))
        self.git("commit", "-qam", "cfg2")
        self.sy("init", "--issue", "10")


if __name__ == "__main__":
    unittest.main()
