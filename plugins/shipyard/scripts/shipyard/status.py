"""Pure: where an issue stands. Matches commits to the plan, and works out the state of each stage."""
from .findings import verdict
from .schemas import RE_FIXES_CHECK, RE_ID, parse_deviation, valid_tdd


def is_base_merge(commit, shas):
    """Whether the commit merges the base into the branch. shas: the branch's own commits, which hold the merged
    commits of any other branch."""
    merged = commit["parents"][1:]
    return bool(merged) and shas.isdisjoint(merged)


def issue_ids(commit, issue):
    """The shipyard IDs in the commit's message that belong to the issue."""
    return [i for i in commit["ids"] if i.startswith(f"{issue}-")]


def match_entries(issue, plan, entries, commits, head, reviewed=None):
    """Match commits (oldest first, each {sha, parents, subject, ids}) to the entries of implementation.json, and
    through them to the plan. Returns the `sy progress` result.
    commits: each plan commit, with a null sha until it is made. extra: the fix commits. by_hand: the commits with no
    ID of this issue. merges: the merges from the base.
    reviewed: the head_sha of the latest review round. fixed_since_review lists the findings that commits claim to
    fix after it; it stays empty when reviewed is not on the branch, so no claim is skipped by mistake."""
    out = {"head": head, "next": None, "commits": [], "extra": [], "by_hand": [], "merges": [], "errors": [],
           "fixed_since_review": []}
    if not plan:
        return out
    order, shas, by_id = [c["id"] for c in plan["commits"]], {c["sha"] for c in commits}, {e["id"]: e for e in entries}
    planned, id_at, errors, after = {}, {}, out["errors"], False
    for c in commits:
        what, at = {"sha": c["sha"], "subject": c["subject"]}, f"{c['sha'][:7]} {c['subject']!r}"
        ids = issue_ids(c, issue)
        if not ids:
            out["merges" if is_base_merge(c, shas) else "by_hand"].append(what)
        for i in ids:
            if i not in by_id:
                errors.append(f"{at}: implementation.json has no entry {i}")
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
            cid = entry["plan"]
            if cid not in order:
                errors.append(f"{at}: {cid} is not in the plan")
            elif cid in planned:
                errors.append(f"{at}: {cid} already has commit {planned[cid]['sha'][:7]}")
            else:
                want = order[len(planned)]
                if cid != want:
                    errors.append(f"{at}: {cid} is out of plan order; the next commit in the plan is {want}")
                planned[cid] = {"id": cid, **record}
        after = after or c["sha"] == reviewed
    out["commits"] = [planned.get(cid, {"id": cid, "sha": None}) for cid in order]
    out["next"] = next((c["id"] for c in out["commits"] if not c["sha"]), None)
    return out


def match_progress(plan, commits, head, reviewed=None, final_checks=()):
    """Match commits (oldest first, each {sha, parents, subject, trailers}) to the plan through their
    Plan:, TDD:, Deviation:, Reviewed-by: and Fixes: trailers. Returns the `sy progress` result.
    reviewed: the head_sha of the latest review round. fixed_since_review lists the findings that Fixes: trailers
    claim after it; it stays empty when reviewed is not on the branch, so no claim is skipped by mistake.
    final_checks: the names of the final checks, which 'Fixes: check <name>' may name.
    merges lists the merges from the base, which need no trailers."""
    out = {"head": head, "next": None, "commits": [], "extra": [], "merges": [], "errors": [],
           "fixed_since_review": []}
    if not plan:
        return out
    order, shas = [c["id"] for c in plan["commits"]], {c["sha"] for c in commits}
    got, errors, since, after = {}, out["errors"], out["fixed_since_review"], False
    for c in commits:
        t, at = c["trailers"], f"{c['sha'][:7]} {c['subject']!r}"
        devs = []
        for v in t.get("deviation", []):
            dev = parse_deviation(v)
            if dev:
                devs.append(dev)
            else:
                errors.append(f"{at}: a Deviation: trailer must be '<minor|flag>: <what> Why: <why>', not {v!r}")
        fixes, fixes_checks = [], []
        for v in t.get("fixes", []):
            m = RE_FIXES_CHECK.match(v)
            if RE_ID["R"].match(v):
                fixes.append(v)
            elif m and m[1] in final_checks:
                fixes_checks.append(m[1])
            elif m:
                errors.append(f"{at}: Fixes: check {m[1]} is not a final check in work.json")
            else:
                errors.append(f"{at}: a Fixes: trailer must name one finding or one final check, for example "
                              f"'Fixes: R2' or 'Fixes: check e2e', not {v!r}")
        if after:
            since += [f for f in fixes if f not in since]
        after = after or c["sha"] == reviewed
        if is_base_merge(c, shas) and not t.keys() & {"plan", "tdd", "deviation", "fixes"}:
            out["merges"].append({"sha": c["sha"], "subject": c["subject"]})
            continue
        ids, tdd = t.get("plan", []), (t.get("tdd") or [""])[0]
        if (ids or tdd) and not valid_tdd(tdd):  # a planned commit needs TDD:; any other commit may have it
            errors.append(f"{at}: the TDD: trailer must be red-seen or 'n/a: <reason>'")
        if not ids:
            if not (devs or fixes or fixes_checks):
                errors.append(f"{at} has no Plan: trailer, so it needs a Fixes: or Deviation: trailer that says why it exists")
            out["extra"].append({"sha": c["sha"], "subject": c["subject"], "tdd": tdd or None, "deviations": devs,
                                 "fixes": fixes, "fixes_checks": fixes_checks})
            continue
        if fixes_checks:
            errors.append(f"{at}: a planned commit cannot have a 'Fixes: check' trailer; fix a failed check in its own commit")
        cid, want = ids[0], order[len(got)] if len(got) < len(order) else None
        if len(ids) > 1:
            errors.append(f"{at} has more than one Plan: trailer")
        if cid not in order:
            errors.append(f"{at}: Plan: {cid} is not in the plan")
            continue
        if cid in got:
            errors.append(f"{at}: {cid} already has commit {got[cid]['sha'][:7]}")
            continue
        if cid != want:
            errors.append(f"{at}: Plan: {cid} is out of plan order; the next commit in the plan is {want}")
        got[cid] = {"id": cid, "sha": c["sha"], "subject": c["subject"], "tdd": tdd or None, "deviations": devs,
                    "reviewed_by": (t.get("reviewed-by") or [None])[0], "fixes": fixes}
    out["commits"] = [got.get(cid, {"id": cid, "sha": None}) for cid in order]
    out["next"] = next((c["id"] for c in out["commits"] if not c["sha"]), None)
    return out


def stages(grill, plan, plan_stale, review, stop, prog):
    """Each stage as (key, label, state, detail). plan_stale: whether grill.json changed after the plan."""
    out = [("grill", "Grill", "done" if grill else "not_started", f"{len(grill['decisions'])} decisions" if grill else "")]
    out.append(("plan", "Plan", ("stale" if plan_stale else "done") if plan else "not_started",
                f"{len(plan['commits'])} commits" + (", approved" if plan.get("approved") else "") if plan else ""))
    n_done, n = sum(1 for c in prog["commits"] if c["sha"]), len(prog["commits"])
    st = "stopped" if stop else "done" if n and n_done == n else "in_progress" if n_done else "not_started"
    out.append(("implement", "Implement", st, f"{n_done} of {n} committed" if n else ""))
    if review:
        out.append(("review", "Review", "stale" if review["rounds"][-1]["range"]["head_sha"] != prog["head"] else "done",
                    verdict(review).replace("_", " ")))
    else:
        out.append(("review", "Review", "not_started", ""))
    return out
