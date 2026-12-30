"""sy begin: whether each stage can start, and what the user must choose first."""
import json, os, unittest

from flow_case import FIX, FlowCase, read


class FlowBegin(FlowCase):
    """Helpers for each stage's tests, and no tests."""
    def begin(self, stage, *args):
        return json.loads(self.sy("begin", stage, "--issue", "10", *args))

    def begin_implement(self, *args):
        """What sy begin implement prints, without its key."""
        out = self.begin("implement", *args)
        self.assertRegex(out.pop("key"), r"^[0-9a-f]{12}$")
        return out

    def files(self):
        """The text and the time of each file under the repo, and each folder."""
        out = {}
        for folder, _, names in os.walk(self.repo):
            out[folder] = None
            for path in (os.path.join(folder, n) for n in names):
                with open(path, "rb") as f:
                    out[path] = f.read(), os.stat(path).st_mtime_ns
        return out


class ChangesNothing(FlowBegin):
    def test_changes_no_file(self):
        def check():
            for args in (["plan-commits"], ["implement"], ["implement", "--fix"], ["implement", "--fix", "R1"], ["review"]):
                with self.subTest(args=args):
                    os.utime(os.path.join(self.repo, "a.txt"))  # a new time makes git status refresh its index
                    before = self.files()
                    self.begin(*args)
                    self.assertEqual(self.files(), before)
        check()  # the issue has no folder yet
        self.start()
        self.implement_and_review()
        check()
        self.sy("stop", "--issue", "10", "--reason", "x")
        check()


class PlanCommits(FlowBegin):
    def write_draft(self, text):
        with open(os.path.join(self.d, "plan-commits.draft.json"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_reports_what_exists(self):
        self.assertEqual(self.begin("plan-commits"),
                         {"end": None, "choices": [], "setup": True, "draft": None, "stored": None})
        self.sy("init", "--issue", "10", "--check", "test=make test")
        plan_commits = json.loads(read(os.path.join(FIX, "plan-commits.json")))
        only_spec = {"spec": plan_commits["spec"]}
        again = ["plan_again", "new_grill", "leave"]
        for draft, stored, choices in [(None, None, []),
                                       ("spec", None, ["continue", *again]),
                                       ("commits", None, ["continue", *again]),
                                       (None, "not_approved", ["continue", *again]),
                                       (None, "approved", again),
                                       ("spec", "approved", ["continue", *again])]:
            with self.subTest(draft=draft, stored=stored):
                if stored:
                    self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10",
                            *(["--approved"] if stored == "approved" else []))
                if draft:
                    self.write_draft(json.dumps(plan_commits if draft == "commits" else only_spec))
                self.assertEqual(self.begin("plan-commits"),
                                 {"end": None, "choices": choices, "setup": False, "draft": draft, "stored": stored})
                if draft:
                    os.remove(os.path.join(self.d, "plan-commits.draft.json"))

    def test_draft_that_cannot_be_used(self):
        self.start()
        for text in ('{"spec": ', "[]", '{"commits": []}'):
            with self.subTest(text=text):
                self.write_draft(text)
                self.assertIn("plan-commits.draft.json", self.sy("begin", "plan-commits", "--issue", "10", ok=False))


class Implement(FlowBegin):
    def start_with_files(self, *files):
        """Set up issue 10 with these files for C1."""
        self.sy("init", "--issue", "10", "--check", "test=make test")
        plan_commits = json.loads(read(os.path.join(FIX, "plan-commits.json")))
        plan_commits["commits"][0]["files"] = list(files)
        draft = os.path.join(self.tmp, "plan-commits.json")
        with open(draft, "w", encoding="utf-8") as f:
            json.dump(plan_commits, f)
        self.sy("put", "plan-commits", draft, "--issue", "10")

    def test_planned_run_reasons_in_order(self):
        """Each state still has the problems of the later checks, so the reason shows which check comes first."""
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.write("other.txt", "new\n")
        self.assertEqual(self.begin("implement"), {"end": "this needs plan-commits.json", "choices": []})
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.git("commit", "-q", "--allow-empty", "-m", "no entry", "-m", "Shipyard-Id: 10-none")
        out = self.begin("implement")
        self.assertIn("implement.json has no entry 10-none", out["end"])
        self.assertEqual(set(out), {"end", "choices"})
        self.git("reset", "-q", "--soft", "HEAD~1")
        self.assertIn("other.txt", self.begin("implement")["end"])

    def test_planned_run_keeps_the_files_of_next(self):
        self.start_with_files("a.txt", "new/two words.txt")
        self.assertEqual(self.begin_implement(),
                         {"end": None, "choices": [], "stop": None, "next": "C1", "keep": []})
        self.write("a.txt", "half done\n")
        os.mkdir(os.path.join(self.repo, "new"))
        self.write("new/two words.txt", "new\n")
        self.assertEqual(self.begin("implement")["keep"], ["a.txt", "new/two words.txt"])
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.write("new/other.txt", "new\n")
        out = self.begin("implement")
        self.assertEqual(out["choices"], [])
        self.assertIn("new/other.txt", out["end"])
        self.assertNotIn("two words", out["end"])  # only the files that the user must act on
        self.assertTrue(os.path.exists(os.path.join(self.d, "stop.json")))

    def test_planned_run_with_nothing_left(self):
        """With every planned commit made, an uncommitted file ends nothing."""
        self.start()
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.write("other.txt", "new\n")
        self.assertEqual(self.begin_implement(),
                         {"end": None, "choices": [], "stop": None, "next": None, "keep": []})

    def test_key(self):
        """The key changes only when an agent that made commits before has the wrong context."""
        def key():
            return self.begin("implement")["key"]
        def start_over():
            preview = json.loads(self.sy("start-over", "--issue", "10"))["preview"]
            self.sy("start-over", "--issue", "10", "--confirm", preview)
        self.start_with_files("a.txt")
        first = key()
        self.commit("feat: C1", "C1")
        self.assertEqual(key(), first)
        self.sy("put", "plan-commits", os.path.join(self.tmp, "plan-commits.json"), "--issue", "10", "--approved")
        self.assertEqual(key(), first)
        start_over()
        second = key()
        start_over()  # with no commit and no entry
        self.start_with_files("a.txt", "b.txt")
        third = key()
        self.start_with_files("a.txt")
        self.assertEqual(len({first, second, third, key()}), 4)

    def test_stopped_planned_run(self):
        self.start()
        self.sy("stop", "--issue", "10", "--commit", "C1", "--reason", "C1 would change D2.")
        out = self.begin("implement")
        self.assertEqual(out["choices"], ["carry_on", "start_over", "leave"])
        self.assertEqual(out["stop"], {"reason": "C1 would change D2.", "commit": "C1", "findings": []})


class FixRun(FlowBegin):
    def test_reasons_in_order(self):
        """Each state still has the problems of the later checks, so the reason shows which check comes first."""
        def end(*args):
            out = self.begin("implement", "--fix", *args)
            self.assertEqual((set(out), out["choices"]), ({"end", "choices"}, []))
            return out["end"]
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.write("other.txt", "new\n")
        self.assertEqual(end("R1"), "this needs plan-commits.json")
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.assertEqual(end("R1"), "a fix run needs a review with open findings")
        os.remove(os.path.join(self.repo, "other.txt"))
        self.implement_and_review()
        review = read(os.path.join(self.d, "review.json"))
        for finding in ("R1", "R2"):
            self.sy("resolve", finding, "--accepted", "--reason", "Fine.", "--issue", "10")
        self.git("reset", "-q", "--hard", "HEAD~1")  # C2 has no commit
        self.git("commit", "-q", "--allow-empty", "-m", "no entry", "-m", "Shipyard-Id: 10-none")
        self.write("other.txt", "new\n")
        self.sy("stop", "--issue", "10", "--reason", "x")
        self.assertEqual(end("R1"), "a fix run needs a review with open findings")
        with open(os.path.join(self.d, "review.json"), "w", encoding="utf-8") as f:
            f.write(review)
        self.assertIn("implement.json has no entry 10-none", end("R1"))
        self.git("reset", "-q", "--soft", "HEAD~1")
        self.assertEqual(end("R1"), "a fix run needs every planned commit, and C2 has no commit")
        os.remove(os.path.join(self.repo, "other.txt"))
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.write("other.txt", "new\n")
        self.assertIn("other.txt", end("R1"))
        os.remove(os.path.join(self.repo, "other.txt"))
        self.assertIsNone(self.begin("implement", "--fix", "R1")["end"])

    def test_findings_to_fix(self):
        self.start()
        self.implement_and_review()
        self.assertEqual(self.begin_implement("--fix", "R2", "R1"),
                         {"end": None, "choices": [], "stop": None, "next": None, "keep": [],
                          "to_fix": ["R1", "R2"], "skipped": []})
        self.commit("fix: R1", fixes=["R1"])
        fixed = {"id": "R1", "reason": "a commit since the review already fixes it"}
        out = self.begin("implement", "--fix")
        self.assertEqual([(f["id"], set(f)) for f in out["open"]], [("R2", {"id", "severity", "finding"})])
        self.assertEqual((out["to_fix"], out["skipped"]), ([], [fixed]))
        self.sy("resolve", "R2", "--accepted", "--reason", "Fine as it is.", "--issue", "10")
        out = self.begin("implement", "--fix", "R1", "R2", "R9")
        self.assertEqual((out["end"], out["to_fix"]), (None, []))
        self.assertEqual(out["skipped"], [fixed, {"id": "R2", "reason": "it is accepted"},
                                          {"id": "R9", "reason": "it is not in the review"}])

    def test_stopped_fix_run(self):
        self.start()
        self.implement_and_review()
        self.sy("stop", "--issue", "10", "--finding", "R1", "--reason", "The fix would change D2.")
        out = self.begin("implement", "--fix", "R1")
        self.assertEqual(out["choices"], ["restart", "leave"])
        self.assertEqual(out["stop"], {"reason": "The fix would change D2.", "commit": None, "findings": ["R1"]})
        self.assertEqual(out["to_fix"], ["R1"])


class Review(FlowBegin):
    def assert_ends(self, reason):
        """sy begin review gives the reason, and sy input review refuses with the same one."""
        self.assertEqual(self.begin("review"), {"end": reason, "choices": []})
        self.assertEqual(self.sy("input", "review", "--issue", "10", ok=False), f"shipyard: {reason}\n")

    def test_reasons_in_order(self):
        """Each state still has the problems of the later checks, so the reason shows which check comes first."""
        def missing(name):
            return (f"Shipyard reviews a branch against its specification and planned commits, and {name} does not "
                    "exist for this issue. To review a branch made outside Shipyard, use a general code review")
        self.assert_ends(missing("work.json"))
        self.sy("init", "--issue", "10", "--check", "test=make test")
        self.write("a.txt", "half done\n")
        self.assert_ends(missing("plan-commits.json"))
        self.sy("put", "plan-commits", os.path.join(FIX, "plan-commits.json"), "--issue", "10")
        self.git("commit", "-q", "--allow-empty", "-m", "no entry", "-m", "Shipyard-Id: 10-none")
        self.sy("stop", "--issue", "10", "--reason", "C1 would change D2.")
        self.assert_ends("the working tree is not clean")
        self.git("checkout", "--", ".")
        self.assert_ends("the implementation is stopped: C1 would change D2.")
        self.sy("stop", "--issue", "10", "--clear")
        self.assert_ends("the commits have problems; run sy progress to see them")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assert_ends("the implementation is not done: C1 has no commit")
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.assertEqual(self.begin("review"), {"end": None, "choices": [], "round": 1})
        self.sy("input", "review", "--issue", "10")

    def test_round(self):
        """The round that the review will get, so the skill can tell it from an earlier one."""
        self.start()
        self.commit("feat: C1", "C1")
        self.commit("feat: C2", "C2", tdd="n/a: glue")
        self.assertEqual(self.begin("review")["round"], 1)
        self.sy("input", "review", "--issue", "10")
        self.assertEqual(self.begin("review")["round"], 1)  # not stored yet
        self.sy("put", "review", os.path.join(FIX, "review.json"), "--issue", "10")
        self.assertEqual(self.begin("review")["round"], 2)

    def test_error_is_not_an_end(self):
        """A stage file that sy cannot read gives no answer, so sy begin fails."""
        self.start()
        with open(os.path.join(self.d, "plan-commits.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        self.assertIn("plan-commits.json must be an object", self.sy("begin", "review", "--issue", "10", ok=False))


if __name__ == "__main__":
    unittest.main()
