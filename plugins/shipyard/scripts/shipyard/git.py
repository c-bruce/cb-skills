"""git and gh input/output. Every call passes an argument list, never a shell string."""
import json, subprocess

from . import ShipyardError

LOG_FORMAT = "%H%x1f%s%x1f%(trailers:only,unfold)%x1e"


def run(args, check=True):
    p = subprocess.run(args, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise ShipyardError(f"{' '.join(args[:3])} failed: {(p.stderr or p.stdout).strip()[:500]}")
    return p.stdout.strip("\n")  # only newlines: strip() also removes the separators in LOG_FORMAT


def repo_root():
    return run(["git", "rev-parse", "--show-toplevel"])


def head():
    return run(["git", "rev-parse", "HEAD"])


def branch():
    return run(["git", "rev-parse", "--abbrev-ref", "HEAD"])


def switch_new(name):
    run(["git", "switch", "-c", name])


def merge_base(base):
    """The fork point from origin/<base>, or from the local <base> when there is no remote copy."""
    run(["git", "fetch", "origin", base], check=False)
    return run(["git", "merge-base", "HEAD", f"origin/{base}"], check=False) or run(["git", "merge-base", "HEAD", base])


def git_path(name):
    return run(["git", "rev-parse", "--git-path", name])


def tree_clean():
    return run(["git", "status", "--porcelain"]) == ""


def changed_files():
    return [x.split(None, 1)[1] for x in run(["git", "status", "--porcelain"]).splitlines() if x.strip()]


def parse_log(text):
    """Pure: parse `git log --format=LOG_FORMAT` output into [{sha, subject, trailers}], trailer keys in lower case."""
    commits = []
    for rec in text.split("\x1e"):
        if not rec.strip():
            continue
        sha, subject, tr = rec.strip("\n").split("\x1f")
        trailers = {}
        for line in tr.splitlines():
            k, sep, v = line.partition(":")
            if sep:
                trailers.setdefault(k.strip().lower(), []).append(v.strip())
        commits.append({"sha": sha, "subject": subject, "trailers": trailers})
    return commits


def commits(base):
    """Each commit after base, oldest first."""
    return parse_log(run(["git", "log", "--reverse", f"--format={LOG_FORMAT}", f"{base}..HEAD"]))


def gh_auth():
    run(["gh", "auth", "status"])


def gh_issue(n):
    return json.loads(run(["gh", "issue", "view", str(n), "--json", "number,title,url"]))


def gh_repo():
    """(owner/name, default branch)."""
    rv = json.loads(run(["gh", "repo", "view", "--json", "nameWithOwner,defaultBranchRef"]))
    return rv["nameWithOwner"], rv["defaultBranchRef"]["name"]
