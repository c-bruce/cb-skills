"""sy record, sy stop and sy input implement."""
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
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Go on.")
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
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Go on.")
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
        """The user's answer outlives the stop, so a later session does not stop again for the same reason."""
        self.start()
        self.implement_and_review()
        clear = ("stop", "--issue", "10", "--clear")
        self.assertIn("there is no stop to answer", self.sy(*clear, "--answer", "Do it.", ok=False))
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "The API is gone.")
        self.assertIn("--answer needs --clear", self.sy("stop", "--issue", "10", "--answer", "x", ok=False))
        self.assertIn("--clear needs --answer", self.sy(*clear, ok=False))
        self.assertIn("--clear needs --answer", self.sy(*clear, "--answer", " ", ok=False))
        self.assertEqual(self.status()["implement"], "stopped")
        self.sy(*clear, "--answer", "Use \"v2\".\nNot v3.")
        self.assertEqual(self.status()["implement"], "done")
        self.sy("stop", "--issue", "10", "--finding", "R1", "R2", "--reason", "Both are wrong.")
        self.sy(*clear, "--answer", "Fix R1 anyway.")
        self.assertEqual(json.loads(read(os.path.join(self.d, "answers.json")))["answers"], [
            {"commit": "C1", "findings": [], "reason": "The API is gone.", "answer": "Use \"v2\".\nNot v3."},
            {"commit": None, "findings": ["R1", "R2"], "reason": "Both are wrong.", "answer": "Fix R1 anyway."}])

    def input(self, *args):
        """What sy input implement writes."""
        path = self.sy("input", "implement", "--issue", "10", *args).strip()
        self.assertEqual(os.path.realpath(path), os.path.realpath(os.path.join(self.d, "implement-input.json")))
        return json.loads(read(path))

    def test_input(self):
        refused = lambda *args: self.sy("input", "implement", "--issue", "10", *args, ok=False)
        self.assertIn("this needs plan-commits.json", refused())
        self.start()
        plan_commits = json.loads(read(os.path.join(self.d, "plan-commits.json")))
        work = json.loads(read(os.path.join(self.d, "work.json")))
        self.assertEqual(self.input(), {
            "issue": work["issue"], "checks": work["checks"], "spec": plan_commits["spec"],
            "planned_commits": plan_commits["commits"], "progress": self.progress(), "keep": [], "answers": [],
            "to_fix": None})
        self.commit("feat: C1", "C1")
        self.commit("by hand")
        self.sy("stop", "--issue", "10", "--commit", "C2", "--reason", "The API is gone.")
        self.assertIn("the user must choose how to go on: The API is gone.", refused())
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Use v2.")
        out = self.input()
        self.assertEqual([c["subject"] for c in out["progress"]["by_hand"]], ["by hand"])
        self.assertEqual([a["answer"] for a in out["answers"]], ["Use v2."])
        self.write("other.txt", "new\n")
        self.assertIn("other.txt", refused())

    def test_input_after_an_interruption(self):
        """A new session has only the input: it goes on from next, with the files and the answers of the earlier one."""
        self.start()
        self.commit("feat: C1", "C1")
        self.sy("stop", "--issue", "10", "--commit", "C2", "--reason", "The API is gone.")
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Use v2.")
        os.makedirs(os.path.join(self.repo, "src", "gpu"))
        self.write("src/gpu/memoryTracker.ts", "half done\n")
        self.record(planned_commit="C2")  # its commit was never made
        out = self.input()
        self.assertEqual([(c["id"], c.get("subject")) for c in out["progress"]["commits"]],
                         [("C1", "feat: C1"), ("C2", None)])
        self.assertEqual((out["progress"]["next"], out["keep"]), ("C2", ["src/gpu/memoryTracker.ts"]))
        self.assertEqual(out["answers"], [{"commit": "C2", "findings": [], "reason": "The API is gone.",
                                           "answer": "Use v2."}])

    def test_input_of_a_fix_run(self):
        self.start()
        self.implement_and_review()
        self.assertIn("expected at least one argument", self.sy("input", "implement", "--issue", "10", "--fix", ok=False))
        [finding] = self.input("--fix", "R2")["to_fix"]
        stored = json.loads(read(os.path.join(self.d, "review.json")))["findings"][1]
        self.assertEqual(finding, {k: stored[k] for k in ("id", "severity", "category", "file", "line", "commit", "ac",
                                                          "finding", "evidence", "suggestion")})
        self.sy("stop", "--issue", "10", "--finding", "R2", "--reason", "R2 is wrong.")
        self.assertIn("R2 is wrong.", self.sy("input", "implement", "--issue", "10", "--fix", "R2", ok=False))
        self.sy("stop", "--issue", "10", "--clear", "--answer", "Fix it anyway.")
        self.commit("fix: R2", fixes=["R2"])
        self.assertEqual(self.input("--fix", "R2")["to_fix"], [])  # only the final checks are left


if __name__ == "__main__":
    unittest.main()
