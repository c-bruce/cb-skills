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
    order, shas = [c["id"] for c in planned_commits], {c["sha"] for c in commits}
    by_id = {e["id"]: e for e in entries}
    planned, id_at, errors, after = {}, {}, out["errors"], False
    for commit in commits:
        what = {"sha": commit["sha"], "subject": commit["subject"]}
        label = f"{commit['sha'][:7]} {commit['subject']!r}"
        ids = issue_ids(commit, issue)
        if not ids:
            out["merges" if is_base_merge(commit, shas) else "by_hand"].append(what)
        for entry_id in ids:
            if entry_id not in by_id:
                errors.append(f"{label}: implement.json has no entry {entry_id}")
                continue
            if entry_id in id_at:
                errors.append(f"{id_at[entry_id]} and {label} both have the ID {entry_id}")
                continue
            id_at[entry_id], entry = label, by_id[entry_id]
            record = {**what, "entry": entry_id, **{k: entry[k] for k in ("tdd", "deviations", "reviewed_by")}}
            if entry["fixes"]:
                findings = [f for f in entry["fixes"] if RE_ID["R"].match(f)]
                checks = [f[len("check "):] for f in entry["fixes"] if f not in findings]
                out["extra"].append({**record, "fixes": findings, "fixes_checks": checks})
                if after:
                    out["fixed_since_review"] += [f for f in findings if f not in out["fixed_since_review"]]
                continue
            planned_id = entry["planned_commit"]
            if planned_id not in order:
                errors.append(f"{label}: {planned_id} is not a planned commit")
            elif planned_id in planned:
                errors.append(f"{label}: {planned_id} already has commit {planned[planned_id]['sha'][:7]}")
            else:
                want = order[len(planned)]
                if planned_id != want:
                    errors.append(f"{label}: {planned_id} is out of order; the next planned commit is {want}")
                planned[planned_id] = {"id": planned_id, **record}
        after = after or commit["sha"] == reviewed
    out["commits"] = [planned.get(cid, {"id": cid, "sha": None}) for cid in order]
    out["next"] = next((c["id"] for c in out["commits"] if not c["sha"]), None)
    return out


def stages(plan_commits, review, stop, progress):
    """Each stage as (key, label, state, detail)."""
    if plan_commits:
        approved = ", approved" if plan_commits["approved"] else ""
        out = [("plan-commits", "Plan commits", "done",
                f"{len(plan_commits['spec']['decisions'])} decisions, {len(plan_commits['commits'])} commits{approved}")]
    else:
        out = [("plan-commits", "Plan commits", "not_started", "")]
    done_count = sum(1 for c in progress["commits"] if c["sha"])
    commit_count = len(progress["commits"])
    state = ("stopped" if stop else "done" if commit_count and done_count == commit_count
             else "in_progress" if done_count else "not_started")
    out.append(("implement", "Implement", state, f"{done_count} of {commit_count} committed" if commit_count else ""))
    if review:
        out.append(("review", "Review",
                    "stale" if review["rounds"][-1]["range"]["head_sha"] != progress["head"] else "done",
                    verdict(review).replace("_", " ")))
    else:
        out.append(("review", "Review", "not_started", ""))
    return out
