"""The base class of the flow tests: a temp git repo, a bare origin, a stub gh on PATH and the shared helpers."""
import json, os, subprocess, sys, tempfile, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SY = [sys.executable, os.path.join(HERE, "..", "scripts", "sy.py")]
FIX = os.path.join(HERE, "fixtures", "inputs")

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


class FlowCase(unittest.TestCase):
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
            json.dump({"planned_commit": "C1", "fixes": [], "tdd": "red-seen", "deviations": [], "reviewed_by": None,
                       **entry}, f)
        return self.sy("record", draft, "--issue", "10", *args, ok=ok).strip()

    def entries(self):
        return json.loads(read(os.path.join(self.d, "implement.json")))["entries"]

    def commit(self, subject, planned_commit=None, fixes=(), end="", **entry):
        """Record and make a commit for a plan entry or for fixes. With neither, it is a commit made by hand.
        end: text after the ID line."""
        line = ""
        if planned_commit or fixes:
            line = self.record(planned_commit=planned_commit, fixes=list(fixes), **entry)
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

    def planned(self):
        """The plan commits that sy progress matches, which must have no errors."""
        return [(c["id"], c.get("subject")) for c in self.progress()["commits"]]
