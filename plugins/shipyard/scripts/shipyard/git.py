"""git and gh input/output. Every call passes an argument list, never a shell string."""
import json, re, subprocess

from . import ShipyardError
from .status import issue_ids

# NUL is the one character that a commit message cannot contain.
LOG_FORMAT = "%H%x00%P%x00%s%x00%B%x00"
# git status can refresh the index, a file of git's own. --no-optional-locks stops that.
STATUS = ("git", "--no-optional-locks", "status", "--porcelain")
RE_ID_LINE = re.compile(r"^Shipyard-Id: (\d+-\S+)[ \t]*$", re.M)


def run(args, check=True):
    # surrogateescape: a file name can hold bytes that are not UTF-8
    p = subprocess.run(args, capture_output=True, text=True, errors="surrogateescape")
    if check and p.returncode != 0:
        raise ShipyardError(f"{' '.join(args[:3])} failed: {(p.stderr or p.stdout).strip()[:500]}")
    return p.stdout.strip("\n")


def repo_root():
    return run(["git", "rev-parse", "--show-toplevel"])


def head():
    return run(["git", "rev-parse", "HEAD"])


def branch():
    return run(["git", "rev-parse", "--abbrev-ref", "HEAD"])


def switch_new(name):
    run(["git", "switch", "-c", name])


def fetch(base):
    """Update origin/<base>. Does nothing when origin is missing or unreachable."""
    run(["git", "fetch", "origin", base], check=False)


def fork_point(base, issue):
    """The commit where the branch left the base. Of the fork points from origin/<base> and the local <base>, the
    newest: either ref can be behind the other. Found from the local refs each time, because a rebase or a merge
    moves it."""
    refs = [r for r in (f"refs/remotes/origin/{base}", f"refs/heads/{base}")
            if run(["git", "rev-parse", "--verify", "--quiet", r], check=False)]
    # With several refs, merge-base takes them as one merged history, which gives the newest fork point.
    fork = run(["git", "merge-base", "HEAD", *refs], check=False) if refs else ""
    if not fork:
        raise ShipyardError(f"cannot find where the branch left {base}; fetch {base} and run this command again")
    return fork if fork != head() else fork_before_merge(refs, issue) or fork


def fork_before_merge(refs, issue):
    """The fork point from before a merge commit put the issue's commits in one of the base refs, or None when none
    did: HEAD is then a commit of the base itself. A `git pull` that merges on the base makes the same graph as a
    merged issue branch, so only an ID of the issue tells them apart."""
    for ref in refs:
        since = run(["git", "rev-list", "--first-parent", "--ancestry-path", f"HEAD..{ref}"]).splitlines()
        if since:
            fork = run(["git", "merge-base", "HEAD", f"{since[-1]}^1"])  # the oldest: the one that added HEAD
            if any(issue_ids(c, issue) for c in commits(fork)):
                return fork
    return None


def git_path(name):
    return run(["git", "rev-parse", "--git-path", name])


def tree_clean():
    return run(STATUS) == ""


def uncommitted(*options):
    """(changed files, untracked files). `git reset --hard` discards the first and leaves the second. options: more
    options for git status, which shows an untracked folder as one entry by default. A rename gives both names."""
    changed, untracked = [], []
    fields = iter(run([*STATUS, "-z", *options]).split("\0")[:-1])  # -z: names have no quotes
    for field in fields:
        state, name = field[:2], field[3:]
        (untracked if state == "??" else changed).append(name)
        if "R" in state or "C" in state:
            changed.append(next(fields))  # the old name is a field of its own
    return changed, untracked


def staged_files():
    return run(["git", "diff", "--cached", "--name-only"]).splitlines()


def staged_tree():
    """The ID of the tree that a commit of the staged changes would have."""
    return run(["git", "write-tree"])


def user():
    return f"{run(['git', 'config', 'user.name'])} <{run(['git', 'config', 'user.email'])}>"


def reset_hard(sha):
    run(["git", "reset", "--hard", sha])


def parse_log(text):
    """Pure: parse `git log --format=LOG_FORMAT` output into [{sha, parents, subject, ids}]. ids: each different ID in
    a Shipyard-Id line of the message, of any issue, in message order."""
    fields = text.split("\0")
    return [{"sha": sha.strip("\n"), "parents": parents.split(), "subject": subject,
             "ids": list(dict.fromkeys(RE_ID_LINE.findall(message)))}
            for sha, parents, subject, message in zip(*(fields[i::4] for i in range(4)))]


def commits(*after):
    """Each commit on the branch that none of the commits in after contains, oldest first."""
    return parse_log(run(["git", "log", "--reverse", f"--format={LOG_FORMAT}", "HEAD", "--not", *after]))


def gh_auth():
    run(["gh", "auth", "status"])


def gh_issue(n):
    return json.loads(run(["gh", "issue", "view", str(n), "--json", "number,title,url"]))


def gh_repo():
    """(owner/name, default branch)."""
    rv = json.loads(run(["gh", "repo", "view", "--json", "nameWithOwner,defaultBranchRef"]))
    return rv["nameWithOwner"], rv["defaultBranchRef"]["name"]
