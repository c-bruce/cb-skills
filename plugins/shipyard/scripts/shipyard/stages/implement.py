"""Implement: progress from the commit trailers, and stop.json."""
import json

from .. import ShipyardError, git, report, store
from ..store import issue_dir, load, locked


def cmd_progress(a):
    d = issue_dir(a.issue)
    with locked(d):
        prog = store.progress(d)
        report.write(d, prog)
    print(json.dumps(prog, indent=2))
    if prog["errors"]:
        raise ShipyardError(f"{len(prog['errors'])} problem(s) in the commit trailers; see errors")


def cmd_stop(a):
    d = issue_dir(a.issue)
    with locked(d):
        plan = load(d, "plan", required=True)
        if a.clear:
            if store.remove(d, "stop"):
                report.write(d)
            return
        if not a.reason:
            raise ShipyardError("give --reason, or --clear")
        if a.commit and a.commit not in {c["id"] for c in plan["commits"]}:
            raise ShipyardError(f"no commit {a.commit} in the plan")
        store.save(d, "stop", {"commit": a.commit, "reason": a.reason, "head_sha": git.head()})
        report.write(d)


def register(sub, put):
    sub("progress", cmd_progress, "match the branch's commits to the plan through their trailers")
    p = sub("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    p.add_argument("--reason")
    p.add_argument("--commit")
    p.add_argument("--clear", action="store_true")
