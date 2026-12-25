"""Implement: progress from the commit trailers, stop.json, and starting over."""
import hashlib, json, os

from .. import ShipyardError, findings, git, report, store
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
        if a.finding and a.finding not in {f["id"] for f in findings.open_findings(load(d, "review", required=True))}:
            raise ShipyardError(f"{a.finding} is not an open finding in review.json")
        store.save(d, "stop", {"commit": a.commit, "finding": a.finding, "reason": a.reason, "head_sha": git.head()})
        report.write(d)


def cmd_start_over(a):
    """Reset to just before the first planned commit. Trailers find it, because they survive a rebase."""
    d = issue_dir(a.issue)
    work = load(d, "work", required=True)
    base_sha = git.fork_point(work["base"], work["issue"]["number"])
    with locked(d):
        to = next((c["parents"][0] for c in git.commits(base_sha) if "plan" in c["trailers"]), git.head())
        discards, leaves = git.uncommitted()
        archive = store.archive_name(d, "review")
        out = {"to": to, "removes": [{"sha": c["sha"], "subject": c["subject"]} for c in git.commits(base_sha, to)],
               "discards": discards, "leaves": leaves, "archives": archive}
        out["preview"] = hashlib.sha256(json.dumps(out).encode()).hexdigest()[:12]
        if a.confirm and a.confirm != out["preview"]:
            raise ShipyardError("the branch or its uncommitted files changed since that preview; run sy start-over "
                                "again and confirm the new one with the user")
        if a.confirm:
            git.reset_hard(to)
            if archive:
                os.rename(os.path.join(d, "review.json"), os.path.join(d, archive))
            store.remove(d, "stop")
            report.write(d)
    print(json.dumps(out, indent=2))


def register(sub, put):
    sub("progress", cmd_progress, "match the branch's commits to the plan through their trailers")
    p = sub("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    p.add_argument("--reason")
    on = p.add_mutually_exclusive_group()
    on.add_argument("--commit", help="the plan commit in progress")
    on.add_argument("--finding", help="the open finding that a fix run stopped on")
    p.add_argument("--clear", action="store_true")
    p = sub("start-over", cmd_start_over, "print what starting over removes, discards and leaves; do it with --confirm")
    p.add_argument("--confirm", metavar="PREVIEW",
                   help="the \"preview\" ID that sy start-over printed, once the user agrees to it: reset the branch, "
                        "archive the review, clear the stop")
