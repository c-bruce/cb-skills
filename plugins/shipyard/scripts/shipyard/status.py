"""Pure: where an issue stands. Matches commits to their entries and the planned commits, and works out the state of each stage."""
from .findings import verdict
from .schemas import RE_ID


def is_base_merge(commit, shas):
    """Whether the commit merges the base into the branch. shas: the branch's own commits, which hold the merged
    commits of any other branch."""
    merged = commit["parents"][1:]
    return bool(merged) and shas.isdisjoint(merged)


def issue_ids(commit, issue):
    """The shipyard IDs in the commit's message that belong to the issue."""
    return [i for i in commit["ids"] if i.startswith(f"{issue}-")]


def match_entries(issue, planned_commits, entries, commits, head, reviewed=None):
    """Match commits (oldest first, each {sha, parents, subject, ids}) to the entries of implement.json, and
    through them to the planned commits. Returns the `sy progress` result.
    commits: each planned commit, with a null sha until it is made. extra: the fix commits. by_hand: the commits with no
    ID of this issue. merges: the merges from the base.
    reviewed: the head_sha of the latest review round. fixed_since_review lists the findings that commits claim to
    fix after it; it stays empty when reviewed is not on the branch, so no claim is skipped by mistake."""
    out = {"head": head, "next": None, "commits": [], "extra": [], "by_hand": [], "merges": [], "errors": [],
           "fixed_since_review": []}
    if not planned_commits:
        return out
    order, shas = [c["id"] for c in planned_commits["commits"]], {c["sha"] for c in commits}
    by_id = {e["id"]: e for e in entries}
    planned, id_at, errors, after = {}, {}, out["errors"], False
    for c in commits:
        what, at = {"sha": c["sha"], "subject": c["subject"]}, f"{c['sha'][:7]} {c['subject']!r}"
        ids = issue_ids(c, issue)
        if not ids:
            out["merges" if is_base_merge(c, shas) else "by_hand"].append(what)
        for i in ids:
            if i not in by_id:
                errors.append(f"{at}: implement.json has no entry {i}")
                continue
            if i in id_at:
                errors.append(f"{id_at[i]} and {at} both have the ID {i}")
                continue
            id_at[i], entry = at, by_id[i]
            record = {**what, "entry": i, **{k: entry[k] for k in ("tdd", "deviations", "reviewed_by")}}
            if entry["fixes"]:
                findings = [f for f in entry["fixes"] if RE_ID["R"].match(f)]
                checks = [f[len("check "):] for f in entry["fixes"] if f not in findings]
                out["extra"].append({**record, "fixes": findings, "fixes_checks": checks})
                if after:
                    out["fixed_since_review"] += [f for f in findings if f not in out["fixed_since_review"]]
                continue
            cid = entry["planned_commit"]
            if cid not in order:
                errors.append(f"{at}: {cid} is not one of the planned commits")
            elif cid in planned:
                errors.append(f"{at}: {cid} already has commit {planned[cid]['sha'][:7]}")
            else:
                want = order[len(planned)]
                if cid != want:
                    errors.append(f"{at}: {cid} is out of order; the next planned commit is {want}")
                planned[cid] = {"id": cid, **record}
        after = after or c["sha"] == reviewed
    out["commits"] = [planned.get(cid, {"id": cid, "sha": None}) for cid in order]
    out["next"] = next((c["id"] for c in out["commits"] if not c["sha"]), None)
    return out


def approval_text(approved):
    return "approved" if approved else "not approved"


def stages(grill, planned_commits, planned_stale, review, stop, prog):
    """Each stage as (key, label, state, detail, approved). approved is None for a stage that needs no approval, and
    False for stale planned commits. planned_stale: whether grill.json changed after they were made."""
    grill_ok = bool(grill and grill.get("approved"))
    planned_ok = bool(planned_commits and planned_commits.get("approved") and not planned_stale)
    out = [("grill", "Grill", "done" if grill else "not_started",
            f"{len(grill['decisions'])} decisions, {approval_text(grill_ok)}" if grill else "", grill_ok),
           ("plan-commits", "Plan commits", ("stale" if planned_stale else "done") if planned_commits else "not_started",
            f"{len(planned_commits['commits'])} commits, {approval_text(planned_ok)}" if planned_commits else "",
            planned_ok)]
    n_done, n = sum(1 for c in prog["commits"] if c["sha"]), len(prog["commits"])
    st = "stopped" if stop else "done" if n and n_done == n else "in_progress" if n_done else "not_started"
    out.append(("implement", "Implement", st, f"{n_done} of {n} committed" if n else "", None))
    if review:
        out.append(("review", "Review", "stale" if review["rounds"][-1]["range"]["head_sha"] != prog["head"] else "done",
                    verdict(review).replace("_", " "), None))
    else:
        out.append(("review", "Review", "not_started", "", None))
    return out
