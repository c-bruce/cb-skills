"""End-to-end test: a temp git repo, a bare origin and a stub gh on PATH."""
import json, os, subprocess, sys, tempfile, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SY = [sys.executable, os.path.join(HERE, "..", "scripts", "shipyard.py")]
FIX = os.path.join(HERE, "fixtures", "inputs")

STUB_GH = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys
    a, state = sys.argv[1:], os.environ["STUB_STATE"]
    open(os.path.join(state, "gh.log"), "a").write(json.dumps(a) + "\\n")
    prs = os.path.join(state, "prs.json")
    if a[:2] == ["issue", "view"]:
        print(json.dumps({"number": 10, "title": "Tracker throws $(touch PWNED) on @octocat formats",
                          "url": "https://github.com/o/demo/issues/10"}))
    elif a[:2] == ["repo", "view"]:
        print(json.dumps({"nameWithOwner": "o/demo", "defaultBranchRef": {"name": "main"}}))
    elif a[:2] == ["pr", "list"]:
        print(open(prs).read() if os.path.exists(prs) else "[]")
    elif a[:2] == ["pr", "create"]:
        open(prs, "w").write(json.dumps([{"number": 21, "url": "https://github.com/o/demo/pull/21"}]))
        print("https://github.com/o/demo/pull/21")
""")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        bin_ = os.path.join(self.tmp, "bin")
        os.makedirs(bin_)
        with open(os.path.join(bin_, "gh"), "w", encoding="utf-8") as f:
            f.write(STUB_GH)
        os.chmod(os.path.join(bin_, "gh"), 0o755)
        self.env = {**os.environ, "PATH": bin_ + os.pathsep + os.environ["PATH"], "STUB_STATE": self.tmp,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        self.repo = os.path.join(self.tmp, "repo")
        self.git("init", "-q", "--bare", os.path.join(self.tmp, "origin.git"), cwd=self.tmp)
        self.git("init", "-q", "-b", "main", self.repo, cwd=self.tmp)
        self.write("a.txt", "a\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.git("remote", "add", "origin", os.path.join(self.tmp, "origin.git"))
        self.git("push", "-q", "origin", "main")
        self.d = os.path.join(self.repo, ".shipyard", "10")

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True, capture_output=True)

    def write(self, name, text):
        with open(os.path.join(self.repo, name), "w") as f:
            f.write(text)

    def sy(self, *args, ok=True):
        p = subprocess.run(SY + list(args), cwd=self.repo, env=self.env, capture_output=True, text=True)
        if ok and p.returncode != 0:
            self.fail(f"{args} failed: {p.stderr}")
        if not ok and p.returncode == 0:
            self.fail(f"{args} should fail")
        return p.stdout + p.stderr

    def commit(self, cid):
        with open(os.path.join(self.repo, "a.txt"), "a") as f:
            f.write(cid + "\n")
        self.git("add", "a.txt")
        self.git("commit", "-qm", f"feat: {cid}", "-m", f"Refs #10\nPlan: {cid}")

    def status(self):
        return {k: v["state"] for k, v in json.loads(self.sy("status", "--issue", "10")).items()}

    def test_full_chain(self):
        self.sy("init", "--issue", "10", "--check", "test=make test", "--final-check", "e2e=make e2e")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "PWNED")))
        self.sy("init", "--issue", "10")  # second call does nothing
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10", ok=False)  # no grill yet
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan_uncovered.json"), "--issue", "10", ok=False)
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10", "--approved-rounds", "0", ok=False)
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10", "--approved-rounds", "2")
        self.assertEqual(json.loads(read(os.path.join(self.d, "plan.json")))["approval"]["rounds"], 2)
        self.sy("begin", "--issue", "10", "--mode", "user-review")
        self.sy("start", "C2", "--issue", "10", ok=False)
        self.sy("start", "C1", "--issue", "10")
        self.commit("C1")
        self.sy("done", "C1", "--issue", "10", "--tdd", "red-seen", ok=False)  # user-review needs outcome
        self.sy("done", "C1", "--issue", "10", "--tdd", "red-seen", "--user-rounds", "2", "--user-outcome", "edited")
        self.sy("deviate", "C1", "--issue", "10", "--what", "Renamed helper.", "--why", "Clearer.",
                "--impact", "minor", "--source", "user")
        self.sy("deviate", "C1", "--issue", "10", "--what", "Changed the public API.", "--why", "AC2 needs it.",
                "--impact", "flag")
        devs = json.loads(read(os.path.join(self.d, "implementation.json")))["commits"][0]["deviations"]
        self.assertEqual([x["impact"] for x in devs], ["minor", "flag"])  # the second does not replace the first
        self.sy("start", "C2", "--issue", "10")
        self.git("commit", "-q", "--allow-empty", "-m", "no plan line")
        self.sy("done", "C2", "--issue", "10", "--tdd", "n/a: glue", "--user-outcome", "approved", ok=False)
        self.commit("C2")
        self.sy("done", "C2", "--issue", "10", "--tdd", "n/a: glue", "--user-outcome", "approved")
        self.sy("packet", "--issue", "10", ok=False)  # not finished
        self.sy("finish", "--issue", "10")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(len(pkt["implementation"]["commits"][0]["deviations"]), 2)
        report = read(os.path.join(self.d, "report.html"))
        self.assertIn("Renamed helper.", report)
        self.assertIn("Changed the public API.", report)
        self.write("a.txt", "reviewer edit\n")
        self.assertIn("working tree changed during the review: a.txt",
                      self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10", ok=False))
        self.git("checkout", "--", "a.txt")
        self.git("commit", "-q", "--allow-empty", "-m", "moved")
        self.assertIn("HEAD moved during the review",
                      self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10", ok=False))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.sy("put", "review", os.path.join(FIX, "review_bad_verdict.json"), "--issue", "10", ok=False)
        r = json.loads(read(os.path.join(FIX, "review.json")))
        r["coverage"] = r["coverage"][:1]  # AC2 left out
        p = os.path.join(self.tmp, "r_missing_ac.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(r, f)
        self.assertIn("one entry for each criterion", self.sy("put", "review", p, "--issue", "10", ok=False))
        del r["coverage"][0]["ac"]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(r, f)
        self.assertIn("each coverage entry needs an ac", self.sy("put", "review", p, "--issue", "10", ok=False))
        r = json.loads(read(os.path.join(FIX, "review.json")))
        r["findings"][0]["ac"] = None  # AC2 is partial with no finding for it
        with open(p, "w", encoding="utf-8") as f:
            json.dump(r, f)
        self.assertIn("AC2 is partial", self.sy("put", "review", p, "--issue", "10", ok=False))
        r["findings"][0]["ac"] = "AC9"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(r, f)
        self.assertIn("AC9 is not a criterion", self.sy("put", "review", p, "--issue", "10", ok=False))
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.assertEqual(self.status(), {"grill": "done", "plan": "done", "implement": "done", "review": "done", "pr": "not_started"})
        url = self.sy("draft", "--issue", "10", "--summary", "Done. Ping @octocat ![x](https://e.x/t.png)")
        self.assertIn("/pull/21", url)
        body = read(os.path.join(self.d, "pr.md"))
        self.assertIn("Closes #10", body)
        self.assertNotIn("@octocat", body)
        self.assertNotIn("![", body)
        log = read(os.path.join(self.tmp, "gh.log")).splitlines()
        create = [json.loads(x) for x in log if '"create"' in x][0]
        self.assertIn("Tracker throws $(touch PWNED) on @octocat formats", create)
        self.sy("draft", "--issue", "10", "--summary", "Again")  # edits the existing PR
        self.assertIn('"edit"', read(os.path.join(self.tmp, "gh.log")))
        self.assertEqual(self.status()["pr"], "done")
        # A changed grill makes the plan, and everything after it, stale.
        g = json.loads(read(os.path.join(FIX, "grill.json")))
        g["outcome"] = "Changed."
        p = os.path.join(self.tmp, "g2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.assertEqual(self.status()["plan"], "stale")
        self.assertEqual(json.loads(self.sy("status", "--issue", "10"))["plan"]["changed"], ["grill.json"])
        self.assertIn("Stale", read(os.path.join(self.d, "report.html")))
        # A grill changed during a review leaves that review stale.
        self.sy("packet", "--issue", "10")
        g["outcome"] = "Changed again."
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.assertEqual(self.status()["review"], "stale")
        # Drafting without a review drops it, and the timeline says so.
        self.sy("drop-review", "--issue", "10")
        self.assertEqual(self.status()["review"], "not_started")
        self.assertIn("Review dropped", read(os.path.join(self.d, "report.html")))
        self.assertIn("no review.json", self.sy("drop-review", "--issue", "10", ok=False))

    def test_stop_and_review_only(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10")
        self.sy("begin", "--issue", "10")
        self.sy("start", "C1", "--issue", "10")
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "C1 would change D2.")
        self.assertEqual(self.status()["implement"], "stopped")
        full = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(full["implement"]["reason"], "C1 would change D2.")
        self.sy("draft", "--issue", "10", "--summary", "x", ok=False)
        # Review-only: a fresh issue folder with no plan or implementation.
        self.sy("init", "--issue", "10", "--check", "test=make test", "--force")
        for k in ("grill", "plan", "implementation"):
            os.remove(os.path.join(self.d, f"{k}.json"))
        self.commit("C1")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertIsNone(pkt["plan"])
        self.sy("put", "review", os.path.join(FIX, "review_no_plan.json"), "--issue", "10")
        self.sy("draft", "--issue", "10", "--summary", "Review only.")
        self.assertEqual(self.status()["review"], "done")

    def test_bad_config_and_dirty_tree(self):
        self.write(".shipyard.json", json.dumps({"checks": [], "protect": []}))
        self.git("add", ".")
        self.git("commit", "-qm", "cfg")
        self.assertIn("may only have the key checks", self.sy("init", "--issue", "10", ok=False))
        self.write(".shipyard.json", json.dumps({"checks": [{"name": "test", "cmd": "make test"}]}))
        self.assertIn("not clean", self.sy("init", "--issue", "10", ok=False))
        self.git("commit", "-qam", "cfg2")
        self.sy("init", "--issue", "10")


if __name__ == "__main__":
    unittest.main()
