"""Review: the input of the reviewer, and review.json."""
import os

from .. import End, ShipyardError, findings, git, report, store
from ..schemas import validate_review, validate_round
from ..store import issue_dir, load, locked, read_json


def earlier(review, prog):
    """The open and accepted findings of the stored review, with only what the reviewer needs to check them again:
    for each open one the commits that claim to fix it, and for each accepted one the user's reason."""
    if not review:
        return []
    keep = ("id", "severity", "category", "file", "line", "finding", "state")
    return [{**{k: f.get(k) for k in keep},
             **({"reason": findings.reason(f)} if f["state"] == "accepted" else
                {"fix_claims": [{"sha": c["sha"], "subject": c["subject"]} for c in prog["extra"] if f["id"] in c["fixes"]]})}
            for f in review["findings"] if f["state"] in ("open", "accepted")]


def begin(a, d):
    """A review can start when every planned commit is made and nothing is uncommitted or stopped."""
    for kind in ("work", "plan-commits"):
        if not load(d, kind):
            raise End(f"Shipyard reviews a branch against its specification and planned commits, and {kind}.json does "
                      f"not exist for this issue. To review a branch made outside Shipyard, use a general code review")
    if not git.tree_clean():
        raise End("the working tree is not clean")
    prog, stop = store.progress(d), load(d, "stop")
    if stop:
        raise End(f"the implementation is stopped: {stop['reason']}")
    if prog["errors"]:
        raise End("the commits have problems; run sy progress to see them")
    if prog["next"]:
        raise End(f"the implementation is not done: {prog['next']} has no commit")
    review = load(d, "review")
    return {"choices": [], "round": len(review["rounds"]) + 1 if review else 1}


def review_input(d):
    """What the reviewer reads. Deletes the draft of an earlier review: the reviewer's Write tool refuses to replace
    a file that it has not read."""
    draft = os.path.join(d, "review.draft.json")
    if os.path.exists(draft):
        os.remove(draft)
    work, plan_commits, prog = load(d, "work"), load(d, "plan-commits"), store.progress(d)
    titles = {c["id"]: c["title"] for c in plan_commits["commits"]}
    return {"issue": work["issue"], "checks": work["checks"],
            "range": {"base_sha": prog["base_sha"], "head_sha": prog["head"]},
            "spec": plan_commits["spec"], "planned_commits": plan_commits["commits"],
            "previous_findings": earlier(load(d, "review"), prog),
            "implementation": {
                "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                             "title": titles[c["id"]]} for c in prog["commits"]],
                "extra": prog["extra"], "by_hand": prog["by_hand"], "merges": prog["merges"]}}


def put_review(a, d, data):
    inp = read_json(os.path.join(d, "review-input.json"))
    h = git.head()
    if h != inp["range"]["head_sha"]:
        raise ShipyardError(f"HEAD moved during the review: the review is of {inp['range']['head_sha'][:7]}, HEAD is now "
                            f"{h[:7]}. The review does not cover the new commits; tell the user")
    if not git.tree_clean():
        changed, untracked = git.uncommitted("--untracked-files=all")
        lists = [f"{heading}:\n  " + "\n  ".join(files)
                 for heading, files in (("Changed", changed), ("Untracked", untracked)) if files]
        raise ShipyardError("\n".join(["the working tree changed during the review. Tell the user, and do not restore "
                                       "or delete these files", *lists]))
    prior = load(d, "review")
    validate_review(data, inp["spec"], inp["planned_commits"], prior)
    review = findings.merge(prior, data, inp["range"])
    validate_round(review)
    store.save(d, "review", review)


def cmd_resolve(a):
    d = issue_dir(a.issue)
    with locked(d):
        review = load(d, "review", required=True)
        store.save(d, "review", findings.resolve(review, a.finding, "accepted" if a.accepted else "open", a.reason))
        report.write(d)


PUT = {"review": put_review}
BEGIN = {"review": begin}
INPUT = {"review": review_input}


def register(sub, put, begin):
    p = sub("resolve", cmd_resolve, "the user's decision on a finding: --accepted with --reason, or --reopen")
    p.add_argument("finding", help="the finding's ID, for example R2")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--accepted", action="store_true")
    how.add_argument("--reopen", action="store_true")
    p.add_argument("--reason")
