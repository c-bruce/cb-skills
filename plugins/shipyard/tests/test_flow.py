"""End-to-end test: a temp git repo, a bare origin and a stub gh on PATH."""
import html, json, os, re, shutil, subprocess, sys, tempfile, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SY = [sys.executable, os.path.join(HERE, "..", "scripts", "sy.py")]
FIX = os.path.join(HERE, "fixtures", "inputs")
REVIEW_SKILL = os.path.join(HERE, "..", "skills", "review", "SKILL.md")

STUB_GH = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys
    a, state = sys.argv[1:], os.environ["STUB_STATE"]
    open(os.path.join(state, "gh.log"), "a").write(json.dumps(a) + "\\n")
    if a[:2] == ["issue", "view"]:
        print(json.dumps({"number": 10, "title": "Tracker throws $(touch PWNED) on @octocat formats",
                          "url": "https://github.com/o/demo/issues/10"}))
    elif a[:2] == ["repo", "view"]:
        print(json.dumps({"nameWithOwner": "o/demo", "defaultBranchRef": {"name": "main"}}))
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
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True, capture_output=True,
                              text=True).stdout.strip()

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

    def record(self, *args, ok=True, **entry):
        """Run sy record on a draft of a planned C1 entry, changed by entry."""
        draft = os.path.join(self.tmp, "entry.json")
        with open(draft, "w", encoding="utf-8") as f:
            json.dump({"plan": "C1", "fixes": [], "tdd": "red-seen", "deviations": [], "reviewed_by": None, **entry}, f)
        return self.sy("record", draft, "--issue", "10", *args, ok=ok).strip()

    def entries(self):
        return json.loads(read(os.path.join(self.d, "implementation.json")))["entries"]

    def commit(self, subject, plan=None, fixes=(), end="", **entry):
        """Record and make a commit for a plan entry or for fixes. With neither, it is a commit made by hand.
        end: text after the ID line."""
        line = self.record(plan=plan, fixes=list(fixes), **entry) if plan or fixes else ""
        with open(os.path.join(self.repo, "a.txt"), "a") as f:
            f.write(subject + "\n")
        self.git("add", "a.txt")
        self.git("commit", "-qm", subject, "-m", f"{line}{end}")

    def progress(self, ok=True):
        out = self.sy("progress", "--issue", "10", ok=ok)
        return json.loads(out[:out.rindex("}") + 1])

    def status(self):
        return {k: v["state"] for k, v in json.loads(self.sy("status", "--issue", "10")).items()}

    def start(self):
        """Set up issue 10 with its grill and plan."""
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10")

    def implement_and_review(self):
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("packet", "--issue", "10")
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")

    def commit_on_main(self):
        """Commit other.txt on the local main, and return to the issue branch."""
        self.git("switch", "-q", "main")
        self.write("other.txt", "other\n")
        self.git("add", "other.txt")
        self.git("commit", "-qm", "other work")
        self.git("switch", "-q", "-")

    def update_origin_main(self):
        """Put a new commit on origin/main only: the local main stays behind, as after a git fetch."""
        self.commit_on_main()
        self.git("push", "-q", "origin", "main")
        self.git("branch", "-qf", "main", "main~1")

    def review_range(self):
        """The files that the range in a new packet changes."""
        self.sy("packet", "--issue", "10")
        rng = json.loads(read(os.path.join(self.d, "review-packet.json")))["range"]
        return self.git("diff", "--name-only", rng["base_sha"], rng["head_sha"]).splitlines()

    def planned(self):
        """The plan commits that sy progress matches, which must have no errors."""
        return [(c["id"], c.get("subject")) for c in self.progress()["commits"]]

    def test_full_chain(self):
        self.sy("init", "--issue", "10", "--check", "test=make test", "--final-check", "e2e=make e2e")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "PWNED")))
        self.sy("init", "--issue", "10")  # second call does nothing
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10", ok=False)  # no grill yet
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan_uncovered.json"), "--issue", "10", ok=False)
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10", "--approved")
        self.assertTrue(json.loads(read(os.path.join(self.d, "plan.json")))["approved"])
        self.assertEqual(self.status()["implement"], "not_started")
        self.assertEqual(self.progress()["next"], "C1")
        self.commit("feat: C1", "C1", reviewed_by="Jane <j@x>", deviations=[
            {"impact": "minor", "what": "Renamed helper.", "why": "Clearer."},
            {"impact": "flag", "what": "Changed the public API.", "why": "AC2 needs it."}])
        prog = self.progress()
        self.assertEqual(prog["next"], "C2")
        self.assertEqual([x["impact"] for x in prog["commits"][0]["deviations"]], ["minor", "flag"])
        self.assertEqual(prog["commits"][0]["reviewed_by"], "Jane <j@x>")
        self.assertEqual(self.status()["implement"], "in_progress")
        self.sy("packet", "--issue", "10", ok=False)  # C2 has no commit
        # An ID with no entry is an error, and sy progress fails. test_status covers each kind.
        self.commit("bad", end="Shipyard-Id: 10-none")
        self.assertTrue(any("no entry 10-none" in x for x in self.progress(ok=False)["errors"]))
        self.assertIn("run sy progress to see them", self.sy("packet", "--issue", "10", ok=False))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.commit("fix: e2e", fixes=["check e2e"], tdd=None,
                    deviations=[{"impact": "flag", "what": "Fixed the e2e setup for C2.", "why": "e2e failed."}])
        prog = self.progress()
        self.assertIsNone(prog["next"])
        self.assertEqual((prog["extra"][0]["subject"], prog["extra"][0]["fixes_checks"]), ("fix: e2e", ["e2e"]))
        self.assertEqual(self.status()["implement"], "done")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(len(pkt["implementation"]["commits"][0]["deviations"]), 2)
        self.assertEqual(len(pkt["implementation"]["extra"]), 1)
        url = self.sy("render", "--issue", "10").strip()
        self.assertTrue(url.startswith("file:///") and url.endswith("/.shipyard/10/report.html"), url)
        report = read(os.path.join(self.d, "report.html"))
        self.assertIn("Renamed helper.", report)
        self.assertIn("Fixed the e2e setup for C2.", report)
        self.assertIn("Changed the public API.", report)
        self.git("commit", "-q", "--allow-empty", "-m", "moved")
        self.assertIn("HEAD moved during the review",
                      self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10", ok=False))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertIn("review.verdict is not a known key", self.sy("put", "review", os.path.join(FIX, "review_bad_verdict.json"), "--issue", "10", ok=False))
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.assertEqual(self.status(), {"grill": "done", "plan": "done", "implement": "done", "review": "done"})
        rv = json.loads(read(os.path.join(self.d, "review.json")))
        self.assertEqual([r["n"] for r in rv["rounds"]], [1])
        self.assertEqual(rv["rounds"][0]["range"], pkt["range"])
        self.assertEqual({f["state"] for f in rv["findings"]}, {"open"})
        # A second round builds on the first. A fix is a claim that the reviewer checks.
        self.commit("fix: assert the count", fixes=["R1"])
        self.assertEqual(self.progress()["fixed_since_review"], ["R1"])
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual([f["id"] for f in pkt["previous_findings"]], ["R1", "R2"])
        self.assertEqual(set(pkt["previous_findings"][0]),
                         {"id", "severity", "category", "file", "line", "finding", "state", "fix_claims"})
        self.assertEqual([c["subject"] for c in pkt["previous_findings"][0]["fix_claims"]], ["fix: assert the count"])
        self.assertEqual(pkt["previous_findings"][1]["fix_claims"], [])
        again = json.loads(read(os.path.join(FIX, "review.json")))
        again["findings"], again["coverage"][1]["met"] = [], "yes"
        again["previous"] = [{"id": "R1", "state": "open", "by": None, "evidence": "..."}]
        p = os.path.join(self.tmp, "again.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(again, f)
        self.assertIn("missing: R2", self.sy("put", "review", p, "--issue", "10", ok=False))
        again["previous"] = [{"id": "R1", "state": "fixed", "by": None, "evidence": "Asserted."},
                             {"id": "R2", "state": "open", "by": None, "evidence": "Still there."}]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(again, f)
        self.sy("put", "review", p, "--issue", "10")
        rv = json.loads(read(os.path.join(self.d, "review.json")))
        self.assertEqual([r["n"] for r in rv["rounds"]], [1, 2])
        self.assertEqual([(f["id"], f["state"]) for f in rv["findings"]], [("R1", "fixed"), ("R2", "open")])
        self.assertEqual(self.progress()["fixed_since_review"], [])  # round 2 checked the claim
        # Only the user accepts a finding, with a reason; the packet passes the reason on.
        self.sy("resolve", "R2", "--accepted", "--issue", "10", ok=False)
        self.sy("resolve", "R2", "--accepted", "--reason", "A Set is not worth it here.", "--issue", "10")
        self.assertEqual(json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]["state"], "accepted")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual([(f["id"], f["state"], f["reason"]) for f in pkt["previous_findings"]],
                         [("R2", "accepted", "A Set is not worth it here.")])
        self.sy("resolve", "R2", "--reopen", "--issue", "10")
        self.assertEqual(json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]["state"], "open")
        # A changed grill makes the plan stale.
        g = json.loads(read(os.path.join(FIX, "grill.json")))
        g["outcome"] = "Changed."
        p = os.path.join(self.tmp, "g2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.assertEqual(self.status()["plan"], "stale")
        self.assertEqual(json.loads(self.sy("status", "--issue", "10"))["plan"]["changed"], ["grill.json"])
        self.assertIn("Stale", read(os.path.join(self.d, "report.html")))
        # A new commit leaves the review stale.
        self.commit("later")
        self.assertEqual(self.status()["review"], "stale")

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

    def test_deviation_text_is_unchanged(self):
        self.start()
        what = "Changed `warn()` to take \"$NAME\" and $(name).\nIt also takes 'null' <now>."
        deviation = {"impact": "flag", "what": what, "why": "`AC2`\n\nneeds \"$1\"."}
        self.commit("feat: C1", "C1", deviations=[deviation])
        self.commit("feat: C2", "C2")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(pkt["implementation"]["commits"][0]["deviations"], [deviation])
        report = read(os.path.join(self.d, "report.html"))
        for text in (deviation["what"], deviation["why"]):
            self.assertRegex(report, r"class='lines[^']*'>" + re.escape(html.escape(text)) + "<")
        self.assertRegex(report, r"\.lines\{white-space:pre-line\}")

    def recorded(self):
        """What sy progress gives for the planned commits, without what git can change."""
        return [{k: v for k, v in c.items() if k not in ("sha", "subject")} for c in self.progress()["commits"]]

    def test_rewritten_commits_keep_their_entries(self):
        self.start()
        self.commit("feat: C1", "C1", deviations=[{"impact": "minor", "what": "Renamed.", "why": "Clearer."}])
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        before, stored = self.recorded(), read(os.path.join(self.d, "implementation.json"))
        def rewritten(change):
            old = [c["sha"] for c in self.progress()["commits"]]
            change()
            new = [c["sha"] for c in self.progress()["commits"]]
            self.assertNotEqual(old[1], new[1])
            self.assertEqual(self.recorded(), before)
            self.assertEqual(read(os.path.join(self.d, "implementation.json")), stored)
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
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertEqual(pkt["implementation"]["merges"], [merge])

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
        self.assertEqual(out, {"to": head, "removes": [], "discards": [], "leaves": [], "archives": []})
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
        self.assertEqual((out["discards"], out["leaves"], out["archives"]), (["a.txt"], ["new.txt"], ["implementation-1.json", "review-1.json"]))
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), sorted(os.listdir(self.d))), before)

    def test_start_over(self):
        self.git("switch", "-qc", "by-hand")
        self.commit("by hand")
        self.start()
        self.implement_and_review()
        self.update_origin_main()
        self.git("rebase", "-q", "origin/main")
        by_hand = self.git("rev-parse", "HEAD~2")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.write("a.txt", "half done\n")
        self.write("new.txt", "new\n")
        review, implementation = (read(os.path.join(self.d, f"{k}.json")) for k in ("review", "implementation"))
        self.confirm_start_over()
        self.assertEqual(self.git("rev-parse", "HEAD"), by_hand)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "by hand")
        self.assertEqual(self.git("status", "--porcelain"), "?? new.txt")
        self.assertEqual(self.progress()["next"], "C1")
        self.assertEqual(self.status(), {"grill": "done", "plan": "done", "implement": "not_started", "review": "not_started"})
        self.assertIn("Review not started.", read(os.path.join(self.d, "report.html")))
        self.assertEqual(read(os.path.join(self.d, "review-1.json")), review)
        self.assertEqual(read(os.path.join(self.d, "implementation-1.json")), implementation)
        self.assertFalse(os.path.exists(os.path.join(self.d, "implementation.json")))
        # A second start over keeps the first archive.
        os.remove(os.path.join(self.repo, "new.txt"))
        self.implement_and_review()
        self.assertEqual(self.confirm_start_over()["archives"], ["implementation-2.json", "review-2.json"])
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
        self.assertEqual(self.confirm_start_over()["archives"], ["implementation-1.json"])
        self.assertEqual(self.progress()["next"], "C1")
        self.git("reset", "-q", "--hard", old_head)
        os.rename(os.path.join(self.d, "implementation-1.json"), os.path.join(self.d, "implementation.json"))
        self.assertEqual(self.planned(), before)

    def test_archives_share_one_number(self):
        """The first start over has no review, so the second must not archive its review as number 1."""
        self.start()
        self.commit("feat: C1", "C1")
        self.confirm_start_over()
        self.implement_and_review()
        self.assertEqual(self.confirm_start_over()["archives"], ["implementation-2.json", "review-2.json"])

    def test_record(self):
        self.start()
        line = self.record()
        self.assertRegex(line, r"^Shipyard-Id: 10-[a-z0-9]{4}$")
        first = {"id": line.split()[1], "plan": "C1", "fixes": [], "tdd": "red-seen", "deviations": [],
                 "reviewed_by": None}
        self.assertEqual(self.entries(), [first])
        # An entry with no commit does not give up its ID: the commit could be on another branch.
        self.assertEqual(self.progress()["next"], "C1")
        second = self.record().split()[1]
        self.assertNotEqual(second, first["id"])
        # --id replaces the whole entry and keeps its ID.
        deviations = [{"impact": "flag", "what": "Changed the API.", "why": "AC2 needs it."}]
        self.assertEqual(self.record("--id", second, tdd="n/a: glue", deviations=deviations), f"Shipyard-Id: {second}")
        self.assertEqual(self.entries(), [first, {**first, "id": second, "tdd": "n/a: glue", "deviations": deviations}])

    def test_record_rejects(self):
        self.sy("init", "--issue", "10", "--check", "test=make test", "--final-check", "e2e=make e2e")
        self.assertIn("plan.json does not exist", self.record(ok=False))
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10")
        c1 = self.record().split()[1]
        before = read(os.path.join(self.d, "implementation.json"))
        for entry, args, error in [({"plan": "C2"}, (), "C2 is not the next commit in the plan, which is C1"),
                                   ({"plan": None, "fixes": ["check test"]}, (), "check test is neither"),
                                   ({"plan": None, "fixes": ["R1"]}, (), "R1 is neither"),
                                   ({}, ("--id", "10-none"), "no entry 10-none in implementation.json")]:
            with self.subTest(entry=entry, args=args):
                self.assertIn(error, self.record(*args, ok=False, **entry))
        self.assertEqual(read(os.path.join(self.d, "implementation.json")), before)
        self.commit("feat: C1", "C1")
        self.assertIn("C1 is not the next commit in the plan, which is C2", self.record(ok=False))
        self.record("--id", c1, tdd="n/a: glue")  # an entry can change after its commit
        self.record(plan=None, fixes=["check e2e"], tdd=None)

    def test_stop(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10")
        self.sy("stop", "--issue", "10", ok=False)  # needs --reason
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "C1 would change D2.")
        self.assertEqual(self.status()["implement"], "stopped")
        full = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(full["implement"]["reason"], "C1 would change D2.")
        self.assertIn("C1 would change D2.", read(os.path.join(self.d, "report.html")))
        self.sy("stop", "--issue", "10", "--clear")
        self.assertEqual(self.status()["implement"], "not_started")
        # A fix run stops on a finding: an open one in review.json, never with a plan commit as well.
        self.assertIn("review.json does not exist",
                      self.sy("stop", "--issue", "10", "--finding", "R1", "--reason", "x", ok=False))
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("packet", "--issue", "10")
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.sy("resolve", "R2", "--accepted", "--reason", "Fine as it is.", "--issue", "10")
        for bad in ("R9", "R2"):
            self.assertIn(f"{bad} is not an open finding",
                          self.sy("stop", "--issue", "10", "--finding", bad, "--reason", "x", ok=False))
        self.assertIn("not allowed with",
                      self.sy("stop", "--issue", "10", "--finding", "R1", "--commit", "C1", "--reason", "x", ok=False))
        self.sy("stop", "--issue", "10", "--finding", "R1", "--reason", "The fix for R1 would change D2.")
        self.assertEqual(json.loads(read(os.path.join(self.d, "stop.json")))["finding"], "R1")
        self.assertEqual(self.status()["implement"], "stopped")
        self.assertIn("stopped", self.sy("packet", "--issue", "10", ok=False))

    def test_review_needs_grill_and_plan(self):
        """Shipyard reviews a branch against its grill and plan; without them sy packet refuses and says why."""
        def refused(name):
            out = self.sy("packet", "--issue", "10", ok=False)
            self.assertIn(f"{name} does not exist", out)
            self.assertIn("against its grill and plan", out)
            self.assertIn("general code review", out)
            self.assertNotRegex(out, r"/[a-z]")  # names no skill
        refused("work.json")
        self.sy("init", "--issue", "10", "--check", "test=make test")
        refused("grill.json")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        refused("plan.json")
        self.sy("put", "plan", os.path.join(FIX, "plan.json"), "--issue", "10")  # not approved
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("packet", "--issue", "10")
        pkt = json.loads(read(os.path.join(self.d, "review-packet.json")))
        self.assertFalse(pkt["plan"].get("approved"))
        g = json.loads(read(os.path.join(FIX, "grill.json")))
        g["outcome"] = "Changed."
        p = os.path.join(self.tmp, "g2.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.sy("put", "grill", p, "--issue", "10")
        self.assertIn("plan.json is stale", self.sy("packet", "--issue", "10", ok=False))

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

    def test_bad_stage_file_on_read(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "grill", os.path.join(FIX, "grill.json"), "--issue", "10")
        p = os.path.join(self.d, "grill.json")
        g = json.loads(read(p))
        g["decisions"][0]["id"] = 5
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f)
        self.assertIn("grill.json.decisions[0].id must be str, not int", self.sy("status", "--issue", "10", ok=False))
        with open(p, "w", encoding="utf-8") as f:
            json.dump([], f)
        self.assertIn("grill.json must be an object", self.sy("status", "--issue", "10", ok=False))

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
        self.assertEqual(self.status()["plan"], "done")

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
