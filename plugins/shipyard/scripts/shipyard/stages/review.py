"""Review: the input of the reviewer, and review.json."""
import os

from .. import End, ShipyardError, findings, git, report, store
from ..schemas import validate_review, validate_round
from ..store import find_issue_dir, load, locked, read_json


def earlier(review, progress):
    """The open and accepted findings of the stored review, with only what the reviewer needs to check them again:
    for each open one the commits that claim to fix it, and for each accepted one the user's reason."""
    if not review:
        return []
    keep = ("id", "severity", "category", "file", "line", "finding", "state")
    return [{**{k: f.get(k) for k in keep},
             **({"reason": findings.reason(f)} if f["state"] == "accepted" else
                {"fix_claims": [{"sha": c["sha"], "subject": c["subject"]} for c in progress["extra"]
                                if f["id"] in c["fixes"]]})}
            for f in review["findings"] if f["state"] in ("open", "accepted")]


def begin(args, issue_dir):
    """A review can start when every planned commit is made and nothing is uncommitted or stopped."""
    for kind in ("work", "plan-commits"):
        if not load(issue_dir, kind):
            raise End(f"Shipyard reviews a branch against its specification and planned commits, and {kind}.json does "
                      f"not exist for this issue. To review a branch made outside Shipyard, use a general code review")
    if not git.tree_clean():
        raise End("the working tree is not clean")
    progress, stop = store.progress(issue_dir), load(issue_dir, "stop")
    if stop:
        raise End(f"the implementation is stopped: {stop['reason']}")
    if progress["errors"]:
        raise End("the commits have problems; run sy progress to see them")
    if progress["next"]:
        raise End(f"the implementation is not done: {progress['next']} has no commit")
    review = load(issue_dir, "review")
    return {"choices": [], "round": len(review["rounds"]) + 1 if review else 1}


def review_input(args, issue_dir, begun):
    """What the reviewer reads. Deletes the draft of an earlier review: the reviewer's Write tool refuses to replace
    a file that it has not read."""
    store.remove(issue_dir, "review.draft")
    work, plan_commits, progress = load(issue_dir, "work"), load(issue_dir, "plan-commits"), store.progress(issue_dir)
    titles = {c["id"]: c["title"] for c in plan_commits["commits"]}
    return {"issue": work["issue"], "checks": work["checks"],
            "range": {"base_sha": progress["base_sha"], "head_sha": progress["head"]},
            "spec": plan_commits["spec"], "planned_commits": plan_commits["commits"],
            "previous_findings": earlier(load(issue_dir, "review"), progress),
            "implementation": {
                "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                             "title": titles[c["id"]]} for c in progress["commits"]],
                "extra": progress["extra"], "by_hand": progress["by_hand"], "merges": progress["merges"]}}


def put_review(issue_dir, data):
    stage_input = read_json(os.path.join(issue_dir, "review-input.json"))
    head = git.head()
    if head != stage_input["range"]["head_sha"]:
        raise ShipyardError(f"HEAD moved during the review: the review is of {stage_input['range']['head_sha'][:7]}, HEAD is "
                            f"now {head[:7]}. The review does not cover the new commits")
    if not git.tree_clean():
        changed, untracked = git.uncommitted("--untracked-files=all")
        lists = [f"{heading}:\n  " + "\n  ".join(files)
                 for heading, files in (("Changed", changed), ("Untracked", untracked)) if files]
        raise ShipyardError("\n".join(["the working tree changed during the review. Do not restore or delete these "
                                       "files", *lists]))
    prior = load(issue_dir, "review")
    validate_review(data, stage_input["spec"], stage_input["planned_commits"], prior)
    review = findings.merge(prior, data, stage_input["range"])
    validate_round(review)
    store.save(issue_dir, "review", review)


def cmd_resolve(args):
    issue_dir = find_issue_dir(args.issue)
    with locked(issue_dir):
        review = load(issue_dir, "review", required=True)
        state = "accepted" if args.accepted else "open"
        store.save(issue_dir, "review", findings.resolve(review, args.finding, state, args.reason))
        report.write(issue_dir)


PUT = {"review": put_review}
BEGIN = {"review": begin}
INPUT = {"review": review_input}


def register(add_command, begin, input_):
    command = add_command("resolve", cmd_resolve,
                          "what the user decides about a finding: --accepted with --reason, or --reopen")
    command.add_argument("finding", help="the finding's ID, for example R2")
    how = command.add_mutually_exclusive_group(required=True)
    how.add_argument("--accepted", action="store_true")
    how.add_argument("--reopen", action="store_true")
    command.add_argument("--reason")
