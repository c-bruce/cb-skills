"""sy input implement, sy approve, sy record, sy stop and sy finish."""
import html, json, os, re, unittest

from flow_case import FIX, FlowCase, read


class Implement(FlowCase):
    def test_deviation_text_is_unchanged(self):
        self.start()
        what = "Changed `warn()` to take \"$NAME\" and $(name).\nIt also takes 'null' <now>."
        deviation = {"impact": "flag", "what": what, "why": "`AC2`\n\nneeds \"$1\"."}
        self.commit("feat: C1", "C1", deviations=[deviation])
        self.commit("feat: C2", "C2")
        self.sy("input", "review", "--issue", "10")
        inp = json.loads(read(os.path.join(self.d, "review-input.json")))
        self.assertEqual(inp["implementation"]["commits"][0]["deviations"], [deviation])
        report = read(os.path.join(self.d, "report.html"))
        for text in (deviation["what"], deviation["why"]):
            self.assertRegex(report, r"class='lines[^']*'>" + re.escape(html.escape(text)) + "<")
        self.assertRegex(report, r"\.lines\{white-space:pre-line\}")

    def test_record(self):
        self.start()
        line = self.record()
        self.assertRegex(line, r"^Shipyard-Id: 10-[a-z0-9]{4}$")
        first = {"id": line.split()[1], "planned_commit": "C1", "fixes": [], "tdd": "red-seen", "deviations": [],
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
        self.assertIn("plan-commits.json does not exist", self.record(ok=False))
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        c1 = self.record().split()[1]
        before = read(os.path.join(self.d, "implement.json"))
        for entry, args, error in [({"planned_commit": "C2"}, (), "C2 is not the next planned commit, which is C1"),
                                   ({"planned_commit": None, "fixes": ["check test"]}, (), "check test is neither"),
                                   ({"planned_commit": None, "fixes": ["R1"]}, (), "R1 is neither"),
                                   ({}, ("--id", "10-none"), "no entry 10-none in implement.json")]:
            with self.subTest(entry=entry, args=args):
                self.assertIn(error, self.record(*args, ok=False, **entry))
        self.assertEqual(read(os.path.join(self.d, "implement.json")), before)
        self.commit("feat: C1", "C1")
        self.assertIn("C1 is not the next planned commit, which is C2", self.record(ok=False))
        self.record("--id", c1, tdd="n/a: glue")  # an entry can change after its commit
        self.record(planned_commit=None, fixes=["check e2e"], tdd=None)

    def test_stop(self):
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.sy("stop", "--issue", "10", ok=False)  # needs --reason
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "C1 would change D2.")
        self.assertEqual(self.status()["implement"], "stopped")
        full = json.loads(self.sy("status", "--issue", "10"))
        self.assertEqual(full["implement"]["reason"], "C1 would change D2.")
        self.assertIn("C1 would change D2.", read(os.path.join(self.d, "report.html")))
        self.sy("stop", "--issue", "10", "--clear")
        self.assertEqual(self.status()["implement"], "not_started")
        # A fix run stops on findings: open ones in review.json, never with a planned commit as well.
        self.assertIn("review.json does not exist",
                      self.sy("stop", "--issue", "10", "--finding", "R1", "--reason", "x", ok=False))
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.sy("input", "review", "--issue", "10")
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.sy("stop", "--issue", "10", "--finding", "R1", "R2", "--reason", "Both are wrong.")
        self.assertEqual(json.loads(read(os.path.join(self.d, "stop.json")))["findings"], ["R1", "R2"])
        self.sy("stop", "--issue", "10", "--clear")
        self.sy("resolve", "R2", "--accepted", "--reason", "Fine as it is.", "--issue", "10")
        for bad in ("R9", "R2"):
            self.assertIn(f"{bad} is not an open finding",
                          self.sy("stop", "--issue", "10", "--finding", "R1", bad, "--reason", "x", ok=False))
        self.assertFalse(os.path.exists(os.path.join(self.d, "stop.json")))
        self.assertIn("not allowed with",
                      self.sy("stop", "--issue", "10", "--finding", "R1", "--commit", "C1", "--reason", "x", ok=False))
        self.sy("stop", "--issue", "10", "--finding", "R1", "--reason", "The fix for R1 would change D2.")
        self.assertEqual(self.status()["implement"], "stopped")
        self.assertIn("stopped", self.sy("input", "review", "--issue", "10", ok=False))

    def test_answer(self):
        """The user's answer outlives the stop, so a new agent does not stop again for the same reason."""
        self.start()
        self.implement_and_review()
        clear = ("stop", "--issue", "10", "--clear")
        self.assertIn("there is no stop to answer", self.sy(*clear, "--answer", "Do it.", ok=False))
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "The API is gone.")
        self.assertIn("--answer needs --clear", self.sy("stop", "--issue", "10", "--answer", "x", ok=False))
        self.assertIn("the answer is empty", self.sy(*clear, "--answer", " ", ok=False))
        self.assertEqual(self.status()["implement"], "stopped")
        self.sy(*clear, "--answer", "Use \"v2\".\nNot v3.")
        self.assertEqual(self.status()["implement"], "done")
        self.sy("stop", "--issue", "10", "--finding", "R1", "R2", "--reason", "Both are wrong.")
        self.sy(*clear, "--answer", "Fix R1 anyway.")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.sy(*clear)  # a stop can be cleared with no answer
        self.assertEqual(json.loads(read(os.path.join(self.d, "answers.json")))["answers"], [
            {"commit": "C1", "findings": [], "reason": "The API is gone.", "answer": "Use \"v2\".\nNot v3."},
            {"commit": None, "findings": ["R1", "R2"], "reason": "Both are wrong.", "answer": "Fix R1 anyway."}])

    def input(self, *args):
        """What sy input implement writes."""
        path = self.sy("input", "implement", "--issue", "10", *args).strip()
        self.assertEqual(os.path.realpath(path), os.path.realpath(os.path.join(self.d, "implement-input.json")))
        return json.loads(read(path))

    def test_input(self):
        """A resumed agent runs it again, and sees what changed since its last run."""
        refused = lambda *args: self.sy("input", "implement", "--issue", "10", *args, ok=False)
        self.assertIn("this needs plan-commits.json", refused())
        self.start()
        plan_commits = json.loads(read(os.path.join(self.d, "plan-commits.json")))
        work = json.loads(read(os.path.join(self.d, "work.json")))
        self.assertEqual(self.input(), {
            "issue": work["issue"], "mode": "autonomous", "checks": work["checks"], "spec": plan_commits["spec"],
            "planned_commits": plan_commits["commits"], "progress": self.progress(), "keep": [], "answers": [],
            "to_fix": None})
        self.commit("feat: C1", "C1")
        self.commit("by hand")
        self.sy("stop", "--issue", "10", "--commit", "C2", "--reason", "The API is gone.")
        self.assertIn("The API is gone. The user must choose how to go on", refused())
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Use v2.")
        out = self.input("--mode", "user-review")
        self.assertEqual((out["mode"], out["progress"]["next"]), ("user-review", "C2"))
        self.assertEqual([c["subject"] for c in out["progress"]["by_hand"]], ["by hand"])
        self.assertEqual([a["answer"] for a in out["answers"]], ["Use v2."])
        self.write("other.txt", "new\n")
        self.assertIn("other.txt", refused())

    def test_input_of_a_fix_run(self):
        self.start()
        self.implement_and_review()
        self.assertIn("expected at least one argument", self.sy("input", "implement", "--issue", "10", "--fix", ok=False))
        [finding] = self.input("--fix", "R2")["to_fix"]
        stored = json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]
        self.assertEqual(finding, {k: stored[k] for k in ("id", "severity", "category", "file", "line", "commit", "ac",
                                                          "finding", "evidence", "suggestion")})
        self.commit("fix: R2", fixes=["R2"])
        self.assertEqual(self.input("--fix", "R2")["to_fix"], [])  # only the final checks are left

    def propose(self, code="one", tdd="red-seen", message="feat: C1\n"):
        """Stage a change with its draft entry and message, as the implementer does before the user reviews them."""
        self.write("a.txt", code + "\n")
        self.git("add", "a.txt")
        drafts = {"implement.draft.json": json.dumps({"planned_commit": "C1", "fixes": [], "tdd": tdd,
                                                      "deviations": []}),
                  "commit-message.draft.txt": message}
        for name, text in drafts.items():
            with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
                f.write(text)

    def approve(self, **options):
        return self.sy("approve", "implement", "--issue", "10", **options)

    def record_draft(self, *args, **options):
        return self.sy("record", os.path.join(self.d, "implement.draft.json"), "--issue", "10", *args, **options)

    def start_user_review(self):
        """Start a user-review run, with a.txt as the file of C1."""
        self.start()
        plan_commits = json.loads(read(os.path.join(FIX, "plan-commits.json")))
        plan_commits["commits"][0]["files"] = ["a.txt"]
        draft = os.path.join(self.tmp, "plan-commits.json")
        with open(draft, "w", encoding="utf-8") as f:
            json.dump(plan_commits, f)
        self.sy("put", "plan-commits", draft, "--issue", "10")
        self.git("config", "user.name", "Jane")
        self.git("config", "user.email", "j@x")
        self.input("--mode", "user-review")

    def test_record_needs_approval(self):
        self.start_user_review()
        self.propose()
        self.assertIn("the user has not approved this commit", self.record_draft(ok=False))
        self.approve()
        for change in ({"code": "two"}, {"tdd": "n/a: glue"}, {"message": "feat: other\n"}):
            with self.subTest(change=change):
                self.propose(**change)
                self.assertIn("changed since the user approved", self.record_draft(ok=False))
        self.assertFalse(os.path.exists(os.path.join(self.d, "implement.json")))
        self.propose()
        entry_id = self.record_draft().split()[1]
        self.propose(tdd="n/a: glue")
        self.assertIn("changed since the user approved", self.record_draft("--id", entry_id, ok=False))

    def test_reviewed_by(self):
        self.start_user_review()
        self.propose()
        self.approve()
        self.record_draft()
        self.assertEqual(self.entries()[0]["reviewed_by"], "Jane <j@x>")
        self.input()  # an autonomous run
        self.assertIn("only a user-review run", self.approve(ok=False))
        self.record_draft()
        self.assertIsNone(self.entries()[1]["reviewed_by"])

    def test_input_deletes_the_approval(self):
        self.start_user_review()
        self.propose()
        self.approve()
        # The change and its drafts stay: a new agent goes on from them, and the user sees them again.
        self.assertEqual(self.input("--mode", "user-review")["keep"], ["a.txt"])
        self.assertIn("the user has not approved this commit", self.record_draft(ok=False))
        self.approve()
        self.record_draft()

    def test_approve_rejects(self):
        self.start_user_review()
        self.propose(message=" \n")
        self.assertIn("commit-message.draft.txt is empty", self.approve(ok=False))
        os.remove(os.path.join(self.d, "commit-message.draft.txt"))
        self.assertIn("commit-message.draft.txt does not exist", self.approve(ok=False))
        self.propose(tdd="green")
        self.assertIn("entry.tdd", self.approve(ok=False))
        self.propose()
        self.git("restore", "--staged", "a.txt")
        self.assertIn("nothing is staged", self.approve(ok=False))

    def test_finish(self):
        """Each state still has the problems of the later checks, so the error shows which check comes first."""
        def refused():
            return self.sy("finish", "implement", "--issue", "10", ok=False)
        self.start()
        self.write("other.txt", "new\n")
        self.git("commit", "-q", "--allow-empty", "-m", "no entry", "-m", "Shipyard-Id: 10-none")
        self.sy("stop", "--issue", "10", "--reason", "The API is gone.")
        self.assertIn("the implementation is stopped: The API is gone.", refused())
        self.sy("stop", "--issue", "10", "--clear")
        self.assertIn("implement.json has no entry 10-none", refused())
        self.git("reset", "-q", "--soft", "HEAD~1")
        self.assertIn("C1 has no commit", refused())
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2")
        self.assertIn("the working tree is not clean", refused())
        os.remove(os.path.join(self.repo, "other.txt"))
        self.assertIs(self.progress()["final_checks_passed"], False)
        self.sy("finish", "implement", "--issue", "10")
        self.assertIs(self.progress()["final_checks_passed"], True)
        self.commit("by hand")
        self.assertIs(self.progress()["final_checks_passed"], False)


if __name__ == "__main__":
    unittest.main()
