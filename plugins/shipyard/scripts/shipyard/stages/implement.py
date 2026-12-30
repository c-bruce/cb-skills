"""Implement: whether it can start, the user's approval of a commit, implement.json, progress from its entries,
stop.json and the answers to it, that the final checks passed, and starting over."""
import hashlib, json, os, secrets, string

from .. import End, ShipyardError, findings, git, report, status, store
from ..schemas import validate_entry
from ..store import issue_dir, load, locked, read_json


PLANNED_RUN_CHOICES = ("carry_on", "start_over", "leave")
FIX_RUN_CHOICES = ("restart", "leave")
MODES = ("autonomous", "user-review")
MESSAGE = "commit-message.draft.txt"  # the implementer commits from it


def begin(a, d):
    """Whether a planned run can start, or with --fix a fix run. The user chooses how to go on from a stop."""
    fix_run = a.fix is not None
    plan_commits, review = load(d, "plan-commits"), load(d, "review")
    if not plan_commits:
        raise End("this needs plan-commits.json")
    if fix_run and not (review and findings.open_findings(review)):
        raise End("a fix run needs a review with open findings")
    prog, stop = store.progress(d), load(d, "stop")
    if prog["errors"]:
        raise End("\n  ".join(["the commits have problems:", *prog["errors"]]))
    if fix_run and prog["next"]:
        raise End(f"a fix run needs every planned commit, and {prog['next']} has no commit")
    choices = FIX_RUN_CHOICES if fix_run else PLANNED_RUN_CHOICES
    return {"key": key(d, plan_commits), "choices": choices if stop else [],
            "stop": stop and {k: stop.get(k) for k in ("reason", "commit", "findings")},
            "next": prog["next"], "keep": files_to_keep(plan_commits, prog["next"], fix_run),
            **(findings_to_fix(review, a.fix, prog["fixed_since_review"]) if fix_run else {})}


def key(d, plan_commits):
    """Changes when an agent that made commits earlier has the wrong context: after a start over, or when the
    specification or the planned commits changed."""
    parts = [plan_commits["spec"], plan_commits["commits"], store.start_overs(d)]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:12]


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


def implement_input(a, d):
    """What the implementer reads. to_fix is null in a planned run. In a fix run it can be empty: only the final
    checks are left. Deletes an approval from an earlier run, so that the user sees that commit again."""
    run = begin(a, d)
    if run["choices"]:
        raise ShipyardError(f"the implementation is stopped: {run['stop']['reason']} The user must choose how to go on")
    store.remove(d, "approval")
    work, plan_commits = load(d, "work"), load(d, "plan-commits")
    to_fix = None
    if a.fix:
        keep = ("id", "severity", "category", "file", "line", "commit", "ac", "finding", "evidence", "suggestion")
        to_fix = [{k: f[k] for k in keep} for f in load(d, "review")["findings"] if f["id"] in run["to_fix"]]
    return {"issue": work["issue"], "mode": a.mode, "checks": work["checks"], "spec": plan_commits["spec"],
            "planned_commits": plan_commits["commits"], "progress": store.progress(d), "keep": run["keep"],
            "answers": store.answers(d), "to_fix": to_fix}


def new_id(issue, taken):
    """An ID that is not in taken. The suffix is random, not a counter: when implement.json is made again, a new
    entry must not match an old commit."""
    while True:
        suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(4))
        if f"{issue}-{suffix}" not in taken:
            return f"{issue}-{suffix}"


def user_review(d):
    """Whether the current run is a user-review run."""
    path = os.path.join(d, "implement-input.json")
    return os.path.exists(path) and read_json(path)["mode"] == "user-review"


def fingerprint(d, draft):
    """Of all that the user approves: the staged changes, the draft entry and the commit message."""
    path = os.path.join(d, MESSAGE)
    if not os.path.exists(path):
        raise ShipyardError(f"{MESSAGE} does not exist")
    with open(path, encoding="utf-8") as f:
        message = f.read()
    if not message.strip():
        raise ShipyardError(f"{MESSAGE} is empty")
    parts = [git.staged_tree(), draft, message]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def cmd_approve(a):
    d = issue_dir(a.issue)
    with locked(d):
        if not user_review(d):
            raise ShipyardError("only a user-review run needs the user's approval")
        draft = read_json(os.path.join(d, "implement.draft.json"))
        check_entry(d, draft)
        if not git.staged_files():
            raise ShipyardError("nothing is staged")
        store.save(d, "approval", {"by": git.user(), "fingerprint": fingerprint(d, draft)})


def reviewer(d, draft):
    """Who approved the commit of this draft entry, or None in an autonomous run."""
    if not user_review(d):
        return None
    approval = load(d, "approval")
    if not approval:
        raise ShipyardError("the user has not approved this commit")
    if approval["fingerprint"] != fingerprint(d, draft):
        raise ShipyardError("the staged changes, the entry or the message changed since the user approved them")
    return approval["by"]


def check_entry(d, draft):
    planned_commits = load(d, "plan-commits", required=True)["commits"]
    validate_entry(draft, planned_commits, load(d, "review"), store.final_checks(load(d, "work", required=True)))


def cmd_record(a):
    d = issue_dir(a.issue)
    draft = read_json(a.file)
    with locked(d):
        check_entry(d, draft)
        entry = {**draft, "reviewed_by": reviewer(d, draft)}
        entries = store.entries(d)
        taken = [e["id"] for e in entries]
        if a.id:
            if a.id not in taken:
                raise ShipyardError(f"no entry {a.id} in implement.json")
            entries[taken.index(a.id)] = {"id": a.id, **entry}
        else:
            following = store.progress(d)["next"]
            if draft["planned_commit"] and draft["planned_commit"] != following:
                raise ShipyardError(f"{draft['planned_commit']} is not the next planned commit, which is {following or 'none'}")
            entries.append({"id": new_id(a.issue, taken), **entry})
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
            if a.answer is not None:
                save_answer(d, a.answer)
            if store.remove(d, "stop"):
                report.write(d)
            return
        if a.answer is not None:
            raise ShipyardError("--answer needs --clear")
        if not a.reason:
            raise ShipyardError("give --reason, or --clear")
        if a.commit and a.commit not in {c["id"] for c in planned_commits}:
            raise ShipyardError(f"{a.commit} is not a planned commit")
        if a.finding:
            still_open = {f["id"] for f in findings.open_findings(load(d, "review", required=True))}
            for i in a.finding:
                if i not in still_open:
                    raise ShipyardError(f"{i} is not an open finding in review.json")
        store.save(d, "stop", {"commit": a.commit, "findings": a.finding, "reason": a.reason, "head_sha": git.head()})
        report.write(d)


def save_answer(d, answer):
    """Add the user's answer to the current stop to answers.json."""
    stop = load(d, "stop")
    if not stop:
        raise ShipyardError("there is no stop to answer")
    if not answer.strip():
        raise ShipyardError("the answer is empty")
    answered = {**{k: stop[k] for k in ("commit", "findings", "reason")}, "answer": answer}
    store.save(d, "answers", {"answers": [*store.answers(d), answered]})


def cmd_finish(a):
    """Store that the final checks passed on HEAD, for a finished implementation only."""
    d = issue_dir(a.issue)
    with locked(d):
        stop, prog = load(d, "stop"), store.progress(d)
        if stop:
            raise ShipyardError(f"the implementation is stopped: {stop['reason']}")
        if prog["errors"]:
            raise ShipyardError("\n  ".join(["the commits have problems:", *prog["errors"]]))
        if prog["next"]:
            raise ShipyardError(f"the implementation is not done: {prog['next']} has no commit")
        if not git.tree_clean():
            raise ShipyardError("the working tree is not clean")
        store.save(d, "final-checks", {"head_sha": prog["head"]})


def cmd_start_over(a):
    """Reset to just before the first commit with an ID of the issue. Commits made by hand before it stay."""
    d = issue_dir(a.issue)
    work = load(d, "work", required=True)
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    with locked(d):
        to = next((c["parents"][0] for c in git.commits(base_sha) if status.issue_ids(c, issue)), git.head())
        discards, leaves = git.uncommitted()
        archives = store.archive_names(d)
        out = {"to": to, "removes": [{"sha": c["sha"], "subject": c["subject"]} for c in git.commits(base_sha, to)],
               "discards": discards, "leaves": leaves, "archives": list(archives.values())}
        out["preview"] = hashlib.sha256(json.dumps(out).encode()).hexdigest()[:12]
        if a.confirm and a.confirm != out["preview"]:
            raise ShipyardError("the branch or its uncommitted files changed since that preview; run sy start-over "
                                "again and confirm the new one with the user")
        if a.confirm:
            git.reset_hard(to)
            store.save(d, "implement", {"entries": store.entries(d)})  # there is none before the first entry
            for kind, name in archives.items():
                os.rename(os.path.join(d, f"{kind}.json"), os.path.join(d, name))
            store.remove(d, "stop")
            report.write(d)
    print(json.dumps(out, indent=2))


BEGIN = {"implement": begin}
INPUT = {"implement": implement_input}


def register(sub, put, begin, input_):
    begin["implement"].add_argument("--fix", nargs="*", metavar="FINDING",
                                    help="a fix run of these findings, for example R1 R3; with none, list the open ones")
    input_["implement"].add_argument("--fix", nargs="+", metavar="FINDING", help="a fix run of these findings")
    input_["implement"].add_argument("--mode", choices=MODES, default=MODES[0],
                                     help="user-review: the user approves each commit")
    sub("approve", cmd_approve, "the user approved the commit in progress: its staged changes, entry and message"
        ).add_argument("stage", choices=list(BEGIN))
    p = sub("record", cmd_record, "save the entry for a commit, before you make it, and print the line for its message")
    p.add_argument("file")
    p.add_argument("--id", help="replace the entry that has this ID")
    sub("progress", cmd_progress, "match the branch's commits to the entries of implement.json and the planned commits")
    p = sub("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    p.add_argument("--reason")
    on = p.add_mutually_exclusive_group()
    on.add_argument("--commit", help="the planned commit in progress")
    on.add_argument("--finding", nargs="+", default=[], help="the open findings that a fix run stopped on")
    p.add_argument("--clear", action="store_true")
    p.add_argument("--answer", help="with --clear: the user's answer to the stop, which the next run reads")
    sub("finish", cmd_finish, "every planned commit is made and the final checks passed on HEAD"
        ).add_argument("stage", choices=list(BEGIN))
    p = sub("start-over", cmd_start_over, "print what starting over removes, discards and leaves; do it with --confirm")
    p.add_argument("--confirm", metavar="PREVIEW",
                   help="the \"preview\" ID that sy start-over printed, once the user agrees to it: reset the branch, "
                        "archive its record and the review, clear the stop")
