"""Implement: whether it can start, implement.json, progress from its entries, stop.json and the answers to it, and
starting over."""
import hashlib, json, os, secrets, string

from .. import End, ShipyardError, findings, git, report, status, store
from ..schemas import validate_entry
from ..store import find_issue_dir, load, locked, read_json


PLANNED_RUN_CHOICES = ("continue", "start_over", "not_now")
FIX_RUN_CHOICES = ("continue", "not_now")


def begin(args, issue_dir):
    """Whether a planned run can start, or with --fix a fix run. The user chooses how to go on from a stop."""
    fix_run = args.fix is not None
    plan_commits, review = load(issue_dir, "plan-commits"), load(issue_dir, "review")
    if not plan_commits:
        raise End("this needs plan-commits.json")
    if fix_run and not (review and findings.open_findings(review)):
        raise End("a fix run needs a review with open findings")
    progress, stop = store.progress(issue_dir), load(issue_dir, "stop")
    if progress["errors"]:
        raise End("\n  ".join(["the commits have problems:", *progress["errors"]]))
    if fix_run and progress["next"]:
        raise End(f"a fix run needs every planned commit, and {progress['next']} has no commit")
    choices = FIX_RUN_CHOICES if fix_run else PLANNED_RUN_CHOICES
    return {"choices": choices if stop else [],
            "stop": stop and {k: stop.get(k) for k in ("reason", "commit", "findings")},
            "next": progress["next"], "keep": files_to_keep(plan_commits, progress["next"], fix_run),
            **(findings_to_fix(review, args.fix, progress["fixed_since_review"]) if fix_run else {})}


def files_to_keep(plan_commits, following, fix_run):
    """The uncommitted files that belong to the next planned commit: they are an earlier run's work. Any other one
    ends the run, unless it is a planned run with only the final checks left."""
    if not following and not fix_run:
        return []
    files = next((c["files"] for c in plan_commits["commits"] if c["id"] == following), [])
    changed, untracked = git.uncommitted("--untracked-files=all")
    others = [f for f in changed + untracked if f not in files]
    if others:
        which = f", which are not files of {following}" if following else ""
        raise End("\n  ".join([f"commit or discard these files{which}:", *others]))
    return changed + untracked


def findings_to_fix(review, named, fixed_since_review):
    """With no findings named, open has the ones that the user can choose from."""
    ids = named or [f["id"] for f in findings.open_findings(review)]
    chosen, skipped = findings.choose(review, ids, fixed_since_review)
    if named:
        return {"to_fix": [f["id"] for f in chosen], "skipped": skipped}
    return {"to_fix": [], "skipped": skipped,
            "open": [{k: f[k] for k in ("id", "severity", "finding")} for f in chosen]}


def implement_input(args, issue_dir, begun):
    """What a run reads. begun: what begin gave for it. to_fix is null in a planned run. In a fix run it can be empty:
    only the final checks are left."""
    if begun["choices"]:
        raise ShipyardError(f"the implementation is stopped, and the user must choose how to go on: {begun['stop']['reason']}")
    work, plan_commits, to_fix = load(issue_dir, "work"), load(issue_dir, "plan-commits"), None
    if "to_fix" in begun:
        keep = ("id", "severity", "category", "file", "line", "commit", "ac", "finding", "evidence", "suggestion")
        to_fix = [{k: f[k] for k in keep} for f in load(issue_dir, "review")["findings"] if f["id"] in begun["to_fix"]]
    return {"issue": work["issue"], "checks": work["checks"], "spec": plan_commits["spec"],
            "planned_commits": plan_commits["commits"], "progress": store.progress(issue_dir), "keep": begun["keep"],
            "answers": store.answers(issue_dir), "to_fix": to_fix}


def new_id(issue, taken):
    """An ID that is not in taken. The suffix is random, not a counter: when implement.json is made again, a new
    entry must not match an old commit."""
    while True:
        suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(4))
        if f"{issue}-{suffix}" not in taken:
            return f"{issue}-{suffix}"


def cmd_record(args):
    issue_dir = find_issue_dir(args.issue)
    draft = read_json(args.file)
    with locked(issue_dir):
        work = load(issue_dir, "work", required=True)
        planned_commits = load(issue_dir, "plan-commits", required=True)["commits"]
        validate_entry(draft, planned_commits, load(issue_dir, "review"), store.final_checks(work))
        entries = store.entries(issue_dir)
        taken = [e["id"] for e in entries]
        if args.id:
            if args.id not in taken:
                raise ShipyardError(f"no entry {args.id} in implement.json")
            entries[taken.index(args.id)] = {"id": args.id, **draft}
        else:
            following = store.progress(issue_dir)["next"]
            if draft["planned_commit"] and draft["planned_commit"] != following:
                raise ShipyardError(f"{draft['planned_commit']} is not the next planned commit, which is {following or 'none'}")
            entries.append({"id": new_id(args.issue, taken), **draft})
        store.save(issue_dir, "implement", {"entries": entries})
        report.write(issue_dir)
    print(f"Shipyard-Id: {args.id or entries[-1]['id']}")


def cmd_progress(args):
    issue_dir = find_issue_dir(args.issue)
    with locked(issue_dir):
        progress = store.progress(issue_dir)
        report.write(issue_dir, progress)
    print(json.dumps(progress, indent=2))
    if progress["errors"]:
        raise ShipyardError(f"{len(progress['errors'])} problem(s) in the commits; see errors")


def cmd_stop(args):
    issue_dir = find_issue_dir(args.issue)
    with locked(issue_dir):
        planned_commits = load(issue_dir, "plan-commits", required=True)["commits"]
        if args.clear:
            clear_stop(issue_dir, args.answer)
            report.write(issue_dir)
            return
        if args.answer:
            raise ShipyardError("--answer needs --clear")
        if not args.reason:
            raise ShipyardError("give --reason, or --clear with --answer")
        if args.commit and args.commit not in {c["id"] for c in planned_commits}:
            raise ShipyardError(f"{args.commit} is not a planned commit")
        if args.finding:
            still_open = {f["id"] for f in findings.open_findings(load(issue_dir, "review", required=True))}
            for finding_id in args.finding:
                if finding_id not in still_open:
                    raise ShipyardError(f"{finding_id} is not an open finding in review.json")
        store.save(issue_dir, "stop", {"commit": args.commit, "findings": args.finding, "reason": args.reason,
                                       "head_sha": git.head()})
        report.write(issue_dir)


def clear_stop(issue_dir, answer):
    """Move the stop to answers.json, with the user's answer."""
    stop = load(issue_dir, "stop")
    if not stop:
        raise ShipyardError("there is no stop to answer")
    if not (answer or "").strip():
        raise ShipyardError("--clear needs --answer, with what the user said")
    answered = {**{k: stop[k] for k in ("commit", "findings", "reason")}, "answer": answer}
    store.save(issue_dir, "answers", {"answers": [*store.answers(issue_dir), answered]})
    store.remove(issue_dir, "stop")


def cmd_start_over(args):
    """Reset to just before the first commit with an ID of the issue. Commits made by hand before it stay."""
    issue_dir = find_issue_dir(args.issue)
    work = load(issue_dir, "work", required=True)
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    with locked(issue_dir):
        reset_to = next((c["parents"][0] for c in git.commits(base_sha) if status.issue_ids(c, issue)), git.head())
        discards, leaves = git.uncommitted()
        archives = store.archive_names(issue_dir, ("implement", "review", "answers"))
        out = {"to": reset_to,
               "removes": [{"sha": c["sha"], "subject": c["subject"]} for c in git.commits(base_sha, reset_to)],
               "discards": discards, "leaves": leaves, "archives": list(archives.values())}
        out["preview"] = hashlib.sha256(json.dumps(out).encode()).hexdigest()[:12]
        if args.confirm and args.confirm != out["preview"]:
            raise ShipyardError("the branch or its uncommitted files changed since that preview; run sy start-over "
                                "again and confirm the new one with the user")
        if args.confirm:
            git.reset_hard(reset_to)
            for kind, name in archives.items():
                os.rename(os.path.join(issue_dir, f"{kind}.json"), os.path.join(issue_dir, name))
            store.remove(issue_dir, "stop")
            report.write(issue_dir)
    print(json.dumps(out, indent=2))


BEGIN = {"implement": begin}
INPUT = {"implement": implement_input}


def register(add_command, begin, input_):
    begin["implement"].add_argument("--fix", nargs="*", metavar="FINDING",
                                    help="a fix run of these findings, for example R1 R3; with none, list the open ones")
    input_["implement"].add_argument("--fix", nargs="+", metavar="FINDING", help="a fix run of these findings")
    command = add_command("record", cmd_record,
                          "save the entry for a commit, before you make it, and print the line for its message")
    command.add_argument("file")
    command.add_argument("--id", help="replace the entry that has this ID")
    add_command("progress", cmd_progress,
                "match the branch's commits to the entries of implement.json and the planned commits")
    command = add_command("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    command.add_argument("--reason")
    on = command.add_mutually_exclusive_group()
    on.add_argument("--commit", help="the planned commit in progress")
    on.add_argument("--finding", nargs="+", default=[], help="the open findings that a fix run stopped on")
    command.add_argument("--clear", action="store_true")
    command.add_argument("--answer", help="with --clear: the user's answer to the stop, for later runs")
    command = add_command("start-over", cmd_start_over,
                          "print what starting over removes, discards and leaves; do it with --confirm")
    command.add_argument("--confirm", metavar="PREVIEW",
                         help="the \"preview\" ID that sy start-over printed, once the user agrees to it: reset the "
                              "branch, archive its record, the review and the answers, clear the stop")
