"""Review: the packet for the reviewer, and review.json."""
import os

from .. import ShipyardError, findings, git, report, store
from ..schemas import validate_review, validate_round
from ..store import issue_dir, load, locked, read_json, write_json


def strip(x):
    return {k: v for k, v in x.items() if k not in ("schema", "inputs")}


def earlier(review, prog):
    """The open and accepted findings of the stored review, with only what the reviewer needs to check them again:
    for each open one the commits whose Fixes: trailer claims to fix it, and for each accepted one the user's reason."""
    if not review:
        return []
    claims = [c for c in prog["commits"] + prog["extra"] if c.get("fixes")]
    keep = ("id", "severity", "category", "file", "line", "finding", "state")
    return [{**{k: f.get(k) for k in keep},
             **({"reason": findings.reason(f)} if f["state"] == "accepted" else
                {"fix_claims": [{"sha": c["sha"], "subject": c["subject"]} for c in claims if f["id"] in c["fixes"]]})}
            for f in review["findings"] if f["state"] in ("open", "accepted")]


def needed(d, kind):
    """A stage file that the review needs. Shipyard reviews a branch against its grill and plan."""
    data = load(d, kind)
    if not data:
        raise ShipyardError(f"Shipyard reviews a branch against its grill and plan, and {kind}.json does not exist for "
                            f"this issue. To review a branch made outside Shipyard, use a general code review")
    return data


def cmd_packet(a):
    d = issue_dir(a.issue)
    work = needed(d, "work")  # before locked(), which makes the folder
    with locked(d):
        grill, plan = needed(d, "grill"), needed(d, "plan")
        if store.changed_inputs(d, plan):
            raise ShipyardError("plan.json is stale: grill.json changed after it was made. Plan the commits again first")
        if not git.tree_clean():
            raise ShipyardError("the working tree is not clean")
        prog, stop = store.progress(d), load(d, "stop")
        if stop:
            raise ShipyardError(f"the implementation is stopped: {stop['reason']}")
        if prog["errors"]:
            raise ShipyardError("the commit trailers have problems; run sy progress to see them")
        if prog["next"]:
            raise ShipyardError(f"the implementation is not done: {prog['next']} has no commit")
        titles = {c["id"]: c["title"] for c in plan["commits"]}
        pkt = {"issue": work["issue"], "checks": work["checks"],
               "range": {"base_sha": prog["base_sha"], "head_sha": prog["head"]},
               "grill": strip(grill), "plan": strip(plan),
               "previous_findings": earlier(load(d, "review"), prog),
               "implementation": {
                   "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                                "title": titles[c["id"]]} for c in prog["commits"]],
                   "extra": prog["extra"], "merges": prog["merges"]}}
        write_json(os.path.join(d, "review-packet.json"), pkt)
    print(os.path.join(d, "review-packet.json"))


def put_review(a, d, data):
    pkt = read_json(os.path.join(d, "review-packet.json"))
    h = git.head()
    if h != pkt["range"]["head_sha"]:
        raise ShipyardError(f"HEAD moved during the review: the packet is for {pkt['range']['head_sha'][:7]}, HEAD is now "
                            f"{h[:7]}. The review does not cover the new commits; tell the user")
    if not git.tree_clean():
        changed, untracked = git.uncommitted("--untracked-files=all")
        lists = [f"{heading}:\n  " + "\n  ".join(files)
                 for heading, files in (("Changed", changed), ("Untracked", untracked)) if files]
        raise ShipyardError("\n".join(["the working tree changed during the review. Tell the user, and do not restore "
                                       "or delete these files", *lists]))
    prior = load(d, "review")
    validate_review(data, pkt["plan"], pkt["grill"], prior)
    review = findings.merge(prior, data, pkt["range"])
    validate_round(review)
    store.save(d, "review", review)


def cmd_resolve(a):
    d = issue_dir(a.issue)
    with locked(d):
        review = load(d, "review", required=True)
        store.save(d, "review", findings.resolve(review, a.finding, "accepted" if a.accepted else "open", a.reason))
        report.write(d)


PUT = {"review": put_review}


def register(sub, put):
    sub("packet", cmd_packet, "write review-packet.json for the reviewer")
    p = sub("resolve", cmd_resolve, "the user's decision on a finding: --accepted with --reason, or --reopen")
    p.add_argument("finding", help="the finding's ID, for example R2")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--accepted", action="store_true")
    how.add_argument("--reopen", action="store_true")
    p.add_argument("--reason")
