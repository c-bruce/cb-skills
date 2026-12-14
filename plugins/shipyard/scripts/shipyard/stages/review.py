"""Review: the packet for the reviewer, and review.json."""
import os

from .. import ShipyardError, findings, git, report, store
from ..schemas import validate_review, validate_round
from ..store import issue_dir, load, locked, read_json, write_json


def strip(x):
    return None if x is None else {k: v for k, v in x.items() if k not in ("schema", "inputs")}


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


def cmd_packet(a):
    d = issue_dir(a.issue)
    with locked(d):
        work, plan, stop = load(d, "work", required=True), load(d, "plan"), load(d, "stop")
        if not git.tree_clean():
            raise ShipyardError("the working tree is not clean")
        prog = store.progress(d)
        if plan:
            if stop:
                raise ShipyardError(f"the implementation is stopped: {stop['reason']}")
            if prog["errors"]:
                raise ShipyardError("the commit trailers have problems; run sy progress to see them")
            if prog["next"]:
                raise ShipyardError(f"the implementation is not done: {prog['next']} has no commit")
        titles = {c["id"]: c["title"] for c in plan["commits"]} if plan else {}
        pkt = {"issue": work["issue"], "checks": work["checks"],
               "range": {"base_sha": work["base_sha"], "head_sha": prog["head"]},
               "grill": strip(load(d, "grill")), "plan": strip(plan),
               "previous_findings": earlier(load(d, "review"), prog),
               "implementation": None if not plan else {
                   "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                                "title": titles[c["id"]]} for c in prog["commits"]],
                   "extra": prog["extra"]}}
        write_json(os.path.join(d, "review-packet.json"), pkt)
    print(os.path.join(d, "review-packet.json"))


def put_review(a, d, data):
    pkt = read_json(os.path.join(d, "review-packet.json"))
    h = git.head()
    if h != pkt["range"]["head_sha"]:
        raise ShipyardError(f"HEAD moved during the review: the packet is for {pkt['range']['head_sha'][:7]}, HEAD is now "
                            f"{h[:7]}. The review does not cover the new commits; tell the user")
    if not git.tree_clean():
        files = git.changed_files()
        raise ShipyardError(
            f"the working tree changed during the review: {', '.join(files[:10])}"
            + (f" and {len(files) - 10} more" if len(files) > 10 else "")
            + ". If the checks wrote all of these files, restore or delete them and run this command again; otherwise tell the user")
    prior = load(d, "review")
    validate_review(data, pkt.get("plan"), pkt.get("grill"), prior)
    review = findings.merge(prior, data, pkt["range"])
    validate_round(review, pkt.get("grill"))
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
