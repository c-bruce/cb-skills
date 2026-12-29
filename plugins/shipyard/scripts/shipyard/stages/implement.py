"""Implement: whether it can start, implement.json, progress from its entries, stop.json, and starting over."""
import hashlib, json, os, secrets, string

from .. import End, ShipyardError, findings, git, report, status, store
from ..schemas import validate_entry
from ..store import issue_dir, load, locked, read_json


PLANNED_RUN_CHOICES = ("carry_on", "start_over", "leave")


def begin(a, d):
    """A planned run can start when the commits match their entries, and the only uncommitted files belong to the next
    planned commit: they are an earlier run's work. The user chooses how to go on from a stop."""
    plan_commits = load(d, "plan-commits")
    if not plan_commits:
        raise End("this needs plan-commits.json")
    prog, stop = store.progress(d), load(d, "stop")
    if prog["errors"]:
        raise End("\n  ".join(["the commits have problems:", *prog["errors"]]))
    keep = []
    if prog["next"]:
        files = next(c["files"] for c in plan_commits["commits"] if c["id"] == prog["next"])
        changed, untracked = git.uncommitted("--untracked-files=all")
        keep = [f for f in changed + untracked if f in files]
        others = [f for f in changed + untracked if f not in files]
        if others:
            raise End("\n  ".join([f"commit or discard these files, which are not files of {prog['next']}:", *others]))
    return {"choices": PLANNED_RUN_CHOICES if stop else [],
            "stop": stop and {k: stop.get(k) for k in ("reason", "commit", "finding")},
            "next": prog["next"], "keep": keep}


def new_id(issue, taken):
    """An ID that is not in taken. The suffix is random, not a counter: when implement.json is made again, a new
    entry must not match an old commit."""
    while True:
        suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(4))
        if f"{issue}-{suffix}" not in taken:
            return f"{issue}-{suffix}"


def cmd_record(a):
    d = issue_dir(a.issue)
    draft = read_json(a.file)
    with locked(d):
        work, planned_commits = load(d, "work", required=True), load(d, "plan-commits", required=True)["commits"]
        validate_entry(draft, planned_commits, load(d, "review"), store.final_checks(work))
        entries = store.entries(d)
        taken = [e["id"] for e in entries]
        if a.id:
            if a.id not in taken:
                raise ShipyardError(f"no entry {a.id} in implement.json")
            entries[taken.index(a.id)] = {"id": a.id, **draft}
        else:
            following = store.progress(d)["next"]
            if draft["planned_commit"] and draft["planned_commit"] != following:
                raise ShipyardError(f"{draft['planned_commit']} is not the next planned commit, which is {following or 'none'}")
            entries.append({"id": new_id(a.issue, taken), **draft})
        store.save(d, "implement", {"entries": entries})
        report.write(d)
    print(f"Shipyard-Id: {a.id or entries[-1]['id']}")


def cmd_progress(a):
    d = issue_dir(a.issue)
    with locked(d):
        prog = store.progress(d)
        report.write(d, prog)
    print(json.dumps(prog, indent=2))
    if prog["errors"]:
        raise ShipyardError(f"{len(prog['errors'])} problem(s) in the commits; see errors")


def cmd_stop(a):
    d = issue_dir(a.issue)
    with locked(d):
        planned_commits = load(d, "plan-commits", required=True)["commits"]
        if a.clear:
            if store.remove(d, "stop"):
                report.write(d)
            return
        if not a.reason:
            raise ShipyardError("give --reason, or --clear")
        if a.commit and a.commit not in {c["id"] for c in planned_commits}:
            raise ShipyardError(f"{a.commit} is not a planned commit")
        if a.finding and a.finding not in {f["id"] for f in findings.open_findings(load(d, "review", required=True))}:
            raise ShipyardError(f"{a.finding} is not an open finding in review.json")
        store.save(d, "stop", {"commit": a.commit, "finding": a.finding, "reason": a.reason, "head_sha": git.head()})
        report.write(d)


def cmd_start_over(a):
    """Reset to just before the first commit with an ID of the issue. Commits made by hand before it stay."""
    d = issue_dir(a.issue)
    work = load(d, "work", required=True)
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    with locked(d):
        to = next((c["parents"][0] for c in git.commits(base_sha) if status.issue_ids(c, issue)), git.head())
        discards, leaves = git.uncommitted()
        archives = store.archive_names(d, ("implement", "review"))
        out = {"to": to, "removes": [{"sha": c["sha"], "subject": c["subject"]} for c in git.commits(base_sha, to)],
               "discards": discards, "leaves": leaves, "archives": list(archives.values())}
        out["preview"] = hashlib.sha256(json.dumps(out).encode()).hexdigest()[:12]
        if a.confirm and a.confirm != out["preview"]:
            raise ShipyardError("the branch or its uncommitted files changed since that preview; run sy start-over "
                                "again and confirm the new one with the user")
        if a.confirm:
            git.reset_hard(to)
            for kind, name in archives.items():
                os.rename(os.path.join(d, f"{kind}.json"), os.path.join(d, name))
            store.remove(d, "stop")
            report.write(d)
    print(json.dumps(out, indent=2))


BEGIN = {"implement": begin}


def register(sub, put):
    p = sub("record", cmd_record, "save the entry for a commit, before you make it, and print the line for its message")
    p.add_argument("file")
    p.add_argument("--id", help="replace the entry that has this ID")
    sub("progress", cmd_progress, "match the branch's commits to the entries of implement.json and the planned commits")
    p = sub("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    p.add_argument("--reason")
    on = p.add_mutually_exclusive_group()
    on.add_argument("--commit", help="the planned commit in progress")
    on.add_argument("--finding", help="the open finding that a fix run stopped on")
    p.add_argument("--clear", action="store_true")
    p = sub("start-over", cmd_start_over, "print what starting over removes, discards and leaves; do it with --confirm")
    p.add_argument("--confirm", metavar="PREVIEW",
                   help="the \"preview\" ID that sy start-over printed, once the user agrees to it: reset the branch, "
                        "archive its record and the review, clear the stop")
