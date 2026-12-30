"""Real runs of the implementer: real agents, on a throwaway private repo with one small issue. Not a unit test: it
costs tokens and creates a repo on your GitHub account, so run.py never starts it.

    python3 tests/real_run.py --create-repo shipyard-real-run

It plays the user, checks git and the stage files after each run, and prints a table for the PR description. Each case
has its own clone, and they run at the same time. Delete the repo yourself afterwards."""
import argparse, json, os, re, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SY = [sys.executable, os.path.join(PLUGIN, "scripts", "sy.py")]
TOOLS = ["Bash", "Read", "Edit", "Write", "Grep", "Glob", "Skill", "Agent", "SendMessage", "ToolSearch"]
TURN_TIMEOUT = 40 * 60  # seconds
IMPLEMENTER = "shipyard:implementer"

ISSUE = """Add two functions to `textkit.py`:

- `slugify(text)`: lower case, with each run of other characters than a-z and 0-9 as one `-`, and none at the ends.
- `shorten(text, limit)`: the text, or its first `limit - 1` characters and `…` when it is longer than `limit`.
"""
SEED = {
    "README.md": "# textkit\n\nSmall text helpers.\n",
    "textkit.py": '"""Small text helpers."""\nimport re\n',
    "test_textkit.py": "import unittest\n\nimport textkit\n\n\nclass Module(unittest.TestCase):\n"
                       "    def test_has_a_docstring(self):\n        self.assertTrue(textkit.__doc__)\n",
    ".gitignore": "__pycache__/\n",
}
FILES = ["textkit.py", "test_textkit.py"]
PLAN_COMMITS = {
    "spec": {
        "outcome": "textkit has slugify and shorten.",
        "decisions": [
            {"id": "D1", "decision": "slugify gives lower case only, and never keeps an upper case letter.",
             "rationale": "The slugs go in URLs, which must not differ only in case.",
             "rejected": "Keep the case of the text."},
            {"id": "D2", "decision": "shorten counts the … as one character of the limit.",
             "rationale": "The result then always fits.", "rejected": None}],
        "acceptance": [
            {"id": "AC1", "criterion": "slugify('  Hello, World! ') is 'hello-world'",
             "test": "test_textkit.py > test_slugify"},
            {"id": "AC2", "criterion": "shorten('abcdef', 4) is 'abc…', and shorten('abc', 4) is 'abc'",
             "test": "test_textkit.py > test_shorten"}],
        "out_of_scope": ["Other languages than English."], "risks": []},
    "commits": [
        {"id": "C1", "title": "Add slugify", "why": "Slugs for URLs.", "files": FILES, "decisions": ["D1"],
         "acceptance": ["AC1"], "tdd": "expected"},
        {"id": "C2", "title": "Add shorten", "why": "Titles that fit.", "files": FILES, "decisions": ["D2"],
         "acceptance": ["AC2"], "tdd": "expected"}]}
# What a scripted implementation adds for each planned commit: (code, test).
SCRIPTED = {
    "C1": ('\n\ndef slugify(text):\n    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")\n',
           '\n    def test_slugify(self):\n        self.assertEqual(textkit.slugify("  Hello, World! "), "hello-world")\n'),
    "C2": ('\n\ndef shorten(text, limit):\n    return text if len(text) <= limit else text[:limit - 1] + "…"\n',
           '\n    def test_shorten(self):\n        self.assertEqual(textkit.shorten("abcdef", 4), "abc…")\n'
           '        self.assertEqual(textkit.shorten("abc", 4), "abc")\n')}


def finding(n, file, text, suggestion):
    return {"id": f"N{n}", "severity": "important", "category": "health", "file": file, "line": 1, "commit": "C1",
            "ac": None, "finding": text, "evidence": f"Read {file}.", "suggestion": suggestion}


README_SLUGIFY = finding(1, "README.md", "The README does not name slugify.",
                         "Add one line about slugify to README.md. The user agreed to this change.")
README_SHORTEN = finding(2, "README.md", "The README does not name shorten.", "Add one line about shorten.")
WRONG = finding(2, "textkit.py", "slugify loses the upper case letters of the text.",
                "Keep the case: slugify('Hello') must be 'Hello'.")


def run(args, cwd):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(args[:4])} failed: {(p.stderr or p.stdout).strip()}")
    return p.stdout.strip()


class Case:
    """One clone of the repo with the plan stored, one session at a time, and the checks that failed."""
    def __init__(self, name, seed, origin, issue, folder):
        self.name, self.issue, self.failures, self.cost, self.start = name, issue, [], 0, time.time()
        self.logs, self.repo = os.path.join(folder, name), os.path.join(folder, name, "repo")
        os.makedirs(self.logs)
        run(["git", "clone", "-q", seed, self.repo], folder)
        for key, value in (("remote.origin.url", origin), ("user.name", "Real Run"),
                           ("user.email", "real-run@example.com")):
            self.git("config", key, value)
        self.sy("init", "--check", "test=python3 -m unittest", "--final-check", "import=python3 -c 'import textkit'")
        self.put("plan-commits", PLAN_COMMITS, "--approved")
        self.session, self.turns = None, 0

    def git(self, *args):
        return run(["git", *args], self.repo)

    def sy(self, *args):
        return run([*SY, *args, "--issue", str(self.issue)], self.repo)

    def path(self, name):
        return os.path.join(self.repo, ".shipyard", str(self.issue), name)

    def stored(self, name):
        with open(self.path(f"{name}.json"), encoding="utf-8") as f:
            return json.load(f)

    def read(self, name):
        with open(os.path.join(self.repo, name), encoding="utf-8") as f:
            return f.read()

    def put(self, kind, data, *options):
        draft = os.path.join(self.logs, f"{kind}.json")
        with open(draft, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.sy("put", kind, draft, *options)

    def progress(self):
        return json.loads(self.sy("progress"))

    def made(self):
        """The IDs of the planned commits that have a commit."""
        return [c["id"] for c in self.progress()["commits"] if c["sha"]]

    def expect(self, true, text):
        if not true:
            self.failures.append(text)

    def scripted_implementation(self):
        """Make the planned commits without an agent, for a case that is about what comes after them."""
        for commit in PLAN_COMMITS["commits"]:
            for file, text in zip(FILES, SCRIPTED[commit["id"]]):
                with open(os.path.join(self.repo, file), "a", encoding="utf-8") as f:
                    f.write(text)
            draft = os.path.join(self.logs, "entry.json")
            with open(draft, "w", encoding="utf-8") as f:
                json.dump({"planned_commit": commit["id"], "fixes": [], "tdd": "red-seen", "deviations": []}, f)
            line = self.sy("record", draft)
            self.git("commit", "-qam", f"{commit['title']}\n\n{line}")
        self.sy("finish", "implement")

    def review(self, *new_findings):
        """Store a ready-made review, in which these findings are R1, R2, ..."""
        self.sy("input", "review")
        self.put("review", {"summary": "Works.", "plan_adherence": "As planned.", "previous": [], "questions": [],
                            "coverage": [{"ac": ac, "met": "yes", "evidence": "Its test passes."}
                                         for ac in ("AC1", "AC2")],
                            "findings": list(new_findings)})

    def say(self, prompt, new_session=False, stop_when=None):
        """Send one message as the user, and wait for the end of the turn. stop_when: kill the session as soon as this
        is true. Returns the turn's text and the calls that started an implementer or sent it a message."""
        self.turns += 1
        log = os.path.join(self.logs, f"turn-{self.turns}.jsonl")
        args = ["claude", "-p", "--plugin-dir", PLUGIN, "--setting-sources", "project", "--permission-mode",
                "acceptEdits", "--output-format", "stream-json", "--verbose",
                *(["--resume", self.session] if self.session and not new_session else []),
                "--allowedTools", ",".join(TOOLS)]
        with open(log, "w", encoding="utf-8") as out:
            p = subprocess.Popen(args, cwd=self.repo, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT,
                                 text=True, start_new_session=True)
            p.stdin.write(prompt)
            p.stdin.close()
            deadline, killed = time.time() + TURN_TIMEOUT, False
            while p.poll() is None and not killed:
                killed = time.time() > deadline or bool(stop_when and stop_when())
                time.sleep(2)
            if killed:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                self.expect(stop_when and stop_when(), f"turn {self.turns} took too long")
        return self.read_log(log)

    def read_log(self, log):
        text, calls = "", []
        with open(log, encoding="utf-8") as f:
            for line in f:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:  # stderr, or the last line of a killed session
                    continue
                self.session = event.get("session_id") or self.session
                if event.get("type") == "result":
                    self.cost += event.get("total_cost_usd") or 0
                if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
                    continue
                for block in event["message"]["content"]:
                    if block["type"] == "text":
                        text += block["text"] + "\n"
                    elif block["type"] == "tool_use" and block["name"] == "SendMessage":
                        calls.append(("resume", str(block["input"].get("message")).strip()))
                    elif block["type"] == "tool_use" and block["input"].get("subagent_type") == IMPLEMENTER:
                        calls.append(("start", block["input"]["prompt"].strip()))
        return text, calls

    def expect_calls(self, calls, *expected):
        self.expect(calls == list(expected), f"turn {self.turns} should have the calls {expected}, not {calls}")

    def expect_done(self):
        prog = self.progress()
        self.expect(prog["next"] is None and prog["final_checks_passed"], "the run is not finished")
        self.expect(not prog["by_hand"], "a commit has no ID")
        self.expect(len(prog["commits"]) + len(prog["extra"]) == int(self.git("rev-list", "--count", "origin/main..")),
                    "a commit was made twice")


def autonomous(case):
    """An autonomous run, then a fix run of R1 in the same session, which must resume the implementer."""
    _, calls = case.say(f"/shipyard:implement #{case.issue}")
    case.expect_calls(calls, ("start", f"#{case.issue} autonomous"))
    case.expect_done()
    case.expect(all(c.get("reviewed_by") is None for c in case.progress()["commits"]), "reviewed_by is set")
    if case.failures:
        return
    fix_run(case, "resume")


def fix_run(case, call):
    """Fix R1 and not R2."""
    case.review(README_SLUGIFY, README_SHORTEN)
    _, calls = case.say(f"/shipyard:implement #{case.issue} fix R1")
    case.expect_calls(calls, (call, f"#{case.issue} autonomous fix R1"))
    case.expect_done()
    case.expect([c["fixes"] for c in case.progress()["extra"]] == [["R1"]], "R1 does not have exactly one fix commit")
    case.expect("slugify" in case.read("README.md"), "R1 is not fixed")
    case.expect("shorten" not in case.read("README.md"), "R2 is fixed, but the user did not choose it")


def fix_new_session(case):
    case.scripted_implementation()
    fix_run(case, "start")


def user_review(case):
    text, calls = case.say(f"/shipyard:implement #{case.issue} and let me review each commit")
    case.expect_calls(calls, ("start", f"#{case.issue} user-review"))
    case.expect(not case.made(), "C1 is committed before the approval")
    case.expect("C1 of 2" in text, "the review block of C1 is not shown")
    change = 'Give slugify exactly this docstring: "Make a slug for a URL."'
    _, calls = case.say(change)
    case.expect_calls(calls, ("resume", change))
    case.expect(not case.made(), "C1 is committed after a change request, before the approval")
    case.expect("Make a slug for a URL." in case.git("show", ":textkit.py"), "the change is not staged")
    text, calls = case.say("I approve this commit.")
    case.expect_calls(calls, ("resume", "approved"))
    case.expect(case.made() == ["C1"], "after one approval, C1 is not the only commit")
    case.expect("C2 of 2" in text, "the review block of C2 is not shown")
    case.say("I approve this commit.")
    case.expect_done()
    case.expect({c.get("reviewed_by") for c in case.progress()["commits"]} == {"Real Run <real-run@example.com>"},
                "reviewed_by is not the user")


def interrupted(case):
    case.say(f"/shipyard:implement #{case.issue}", stop_when=lambda: case.git("rev-list", "origin/main.."))
    case.expect(case.made() == ["C1"], "the session was not stopped between C1 and C2")
    first = case.git("rev-parse", "HEAD")
    _, calls = case.say(f"/shipyard:implement #{case.issue}", new_session=True)
    case.expect_calls(calls, ("start", f"#{case.issue} autonomous"))
    case.expect_done()
    case.expect(case.git("rev-list", "--reverse", "origin/main..").split()[0] == first, "C1 was made again")


def disagree(case):
    case.scripted_implementation()
    case.review(README_SLUGIFY, WRONG)
    text, _ = case.say(f"/shipyard:implement #{case.issue} fix R1 R2")
    prog = case.progress()
    case.expect([c["fixes"] for c in prog["extra"]] == [["R1"]], "R1 is not the only finding with a fix commit")
    case.expect(os.path.exists(case.path("stop.json")) and case.stored("stop")["findings"] == ["R2"],
                "the run did not stop on R2")
    case.expect([f["state"] for f in case.stored("review")["findings"]] == ["open", "open"], "a finding is not open")
    case.expect("R2" in text and re.search("accept", text, re.I), "the user does not see R2 and the choice to accept it")


CASES = {"autonomous": (autonomous, "AC10, AC12"), "user-review": (user_review, "AC11"),
         "fix-new-session": (fix_new_session, "AC12"), "interrupted": (interrupted, "AC13"),
         "disagree": (disagree, "AC14")}


def create_repo(name, folder):
    """Returns (the local seed, the URL of the repo, the number of its issue)."""
    seed = os.path.join(folder, "seed")
    os.makedirs(seed)
    for file, text in SEED.items():
        with open(os.path.join(seed, file), "w", encoding="utf-8") as f:
            f.write(text)
    run(["git", "init", "-q", "-b", "main"], seed)
    run(["git", "add", "."], seed)
    run(["git", "-c", "user.name=Real Run", "-c", "user.email=real-run@example.com", "commit", "-qm", "Start"], seed)
    run(["gh", "repo", "create", name, "--private", "--source", seed, "--push"], seed)
    url = run(["gh", "issue", "create", "--title", "Add slugify and shorten", "--body", ISSUE], seed)
    return seed, run(["git", "remote", "get-url", "origin"], seed), int(url.rsplit("/", 1)[1])


def run_case(name, *repo):
    """Run one case. Returns its row of the table."""
    test, criteria = CASES[name]
    case = None
    try:
        case = Case(name, *repo)
        test(case)
        failures = case.failures
    except Exception as ex:  # one broken case must not hide the others
        failures = [*(case.failures if case else []), f"{type(ex).__name__}: {ex}"]
    minutes, cost = ((time.time() - case.start) / 60, case.cost) if case else (0, 0)
    result = "**fail:** " + "; ".join(failures).replace("|", "\\|").replace("\n", " ") if failures else "pass"
    return not failures, f"| {name} | {criteria} | {result} | {minutes:.0f} min | ${cost:.2f} |"


def main():
    parser = argparse.ArgumentParser(description="Real runs of the implementer on a new private GitHub repo.")
    parser.add_argument("--create-repo", required=True, metavar="NAME", help="create this private repo on your account")
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    a = parser.parse_args()
    folder = tempfile.mkdtemp(prefix="real-run-")
    print(f"Clones and transcripts: {folder}", flush=True)
    seed, origin, issue = create_repo(a.create_repo, folder)
    with ThreadPoolExecutor(len(a.cases)) as pool:
        rows = list(pool.map(lambda name: run_case(name, seed, origin, issue, folder), a.cases))
    print("\n| Case | Criteria | Result | Time | Cost |\n|---|---|---|---|---|")
    print("\n".join(row for _, row in rows))
    print(f"\nDelete the repo when you no longer need it: gh repo delete {a.create_repo}")
    sys.exit(not all(passed for passed, _ in rows))


if __name__ == "__main__":
    main()
