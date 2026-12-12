#!/usr/bin/env python3
"""sy: the command line of the shipyard plugin: stage files, report and GitHub helper.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, html, json, os, sys

from shipyard import VERSION, ShipyardError, git, status, store
from shipyard.schemas import (CONFIG, RE_REPO, SEV_ORDER, TEMPLATES, parse_checks, safe_url, slug, validate_grill,
                              validate_plan, validate_review)
from shipyard.status import match_progress
from shipyard.store import changed_inputs, issue_dir, load, locked, read_json, write_json


def die(msg):
    sys.exit(f"shipyard: {msg}")


def fail(msg):
    raise ShipyardError(msg)


def save(d, kind, data, inputs=None):
    store.save(d, kind, data, inputs)
    write_report(d)


def progress(d):
    work, plan = load(d, "work", required=True), load(d, "plan")
    return match_progress(plan, git.commits(work["base_sha"]) if plan else [], git.head())


# ---------- commands ----------

def cmd_init(a):
    root, d = git.repo_root(), issue_dir(a.issue)
    if os.path.exists(os.path.join(d, "work.json")) and not a.force:
        print(os.path.join(d, "work.json"))
        return
    git.gh_auth()
    if not git.tree_clean():
        fail("the working tree is not clean; commit or stash first")
    iss = git.gh_issue(a.issue)
    repo, base = git.gh_repo()
    if not RE_REPO.match(repo):
        fail(f"unexpected repo name {repo!r}")
    checks = {c["name"]: c for c in store.config_checks(root) + parse_checks(a.check, "commit") + parse_checks(a.final_check, "final")}
    if not any(c["when"] == "commit" for c in checks.values()):
        fail(f"give one or more --check NAME=COMMAND, or add checks to {CONFIG}")
    branch = git.branch()
    if branch == base:
        branch = f"{a.issue}-{slug(iss['title'])}"
        git.switch_new(branch)
    base_sha = git.merge_base(base)
    store.exclude_folder()
    with locked(d):
        save(d, "work", {"issue": {"number": iss["number"], "title": iss["title"], "url": safe_url(iss["url"]), "repo": repo},
                         "base": base, "base_sha": base_sha, "branch": branch, "checks": list(checks.values())})
    print(os.path.join(d, "work.json"))


def cmd_put(a):
    d = issue_dir(a.issue)
    data = read_json(a.file)
    with locked(d):
        load(d, "work", required=True)
        if a.kind == "grill":
            validate_grill(data)
            keep = {k: data[k] for k in TEMPLATES["grill"]}
            save(d, "grill", keep)
        elif a.kind == "plan":
            g = load(d, "grill", required=True)
            validate_plan(data, g)
            save(d, "plan", {"commits": data["commits"], "approved": a.approved}, inputs=["grill"])
        else:
            pkt = read_json(os.path.join(d, "review-packet.json"))
            h = git.head()
            if h != pkt["range"]["head_sha"]:
                fail(f"HEAD moved during the review: the packet is for {pkt['range']['head_sha'][:7]}, HEAD is now "
                     f"{h[:7]}. The review does not cover the new commits; tell the user")
            if not git.tree_clean():
                files = git.changed_files()
                fail(f"the working tree changed during the review: {', '.join(files[:10])}"
                     + (f" and {len(files) - 10} more" if len(files) > 10 else "")
                     + ". If the checks wrote all of these files, restore or delete them and run this command again; otherwise tell the user")
            validate_review(data, pkt.get("plan"), pkt.get("grill"))
            keep = {k: data[k] for k in TEMPLATES["review"]}
            save(d, "review", {"range": pkt["range"], **keep})
    print(os.path.join(d, f"{a.kind}.json"))


def cmd_progress(a):
    d = issue_dir(a.issue)
    with locked(d):
        prog = progress(d)
        write_report(d, prog)
    print(json.dumps(prog, indent=2))
    if prog["errors"]:
        fail(f"{len(prog['errors'])} problem(s) in the commit trailers; see errors")


def cmd_stop(a):
    d = issue_dir(a.issue)
    with locked(d):
        plan = load(d, "plan", required=True)
        if a.clear:
            if store.remove(d, "stop"):
                write_report(d)
            return
        if not a.reason:
            fail("give --reason, or --clear")
        if a.commit and a.commit not in {c["id"] for c in plan["commits"]}:
            fail(f"no commit {a.commit} in the plan")
        save(d, "stop", {"commit": a.commit, "reason": a.reason, "head_sha": git.head()})


def cmd_packet(a):
    d = issue_dir(a.issue)
    with locked(d):
        work, plan, stop = load(d, "work", required=True), load(d, "plan"), load(d, "stop")
        if not git.tree_clean():
            fail("the working tree is not clean")
        prog = progress(d)
        if plan:
            if stop:
                fail(f"the implementation is stopped: {stop['reason']}")
            if prog["errors"]:
                fail("the commit trailers have problems; run sy progress to see them")
            if prog["next"]:
                fail(f"the implementation is not done: {prog['next']} has no commit")
        titles = {c["id"]: c["title"] for c in plan["commits"]} if plan else {}
        pkt = {"issue": work["issue"], "checks": work["checks"],
               "range": {"base_sha": work["base_sha"], "head_sha": prog["head"]},
               "grill": strip(load(d, "grill")), "plan": strip(plan),
               "implementation": None if not plan else {
                   "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                                "title": titles[c["id"]]} for c in prog["commits"]],
                   "extra": prog["extra"]}}
        write_json(os.path.join(d, "review-packet.json"), pkt)
    print(os.path.join(d, "review-packet.json"))


def strip(x):
    return None if x is None else {k: v for k, v in x.items() if k not in ("schema", "inputs")}


def cmd_status(a):
    d = issue_dir(a.issue)
    plan, stop = load(d, "plan"), load(d, "stop")
    out = {}
    for k, _, st, _ in stages(d, progress(d)):
        out[k] = {"state": st}
    if out["plan"]["state"] == "stale":
        out["plan"]["changed"] = changed_inputs(d, plan)
    if stop:
        out["implement"]["reason"] = stop["reason"]
    print(json.dumps(out, indent=2))


def cmd_render(a):
    d = issue_dir(a.issue)
    load(d, "work", required=True)
    print(write_report(d))


def cmd_template(a):
    print(json.dumps(TEMPLATES[a.kind], indent=2))


# ---------- report ----------

def stages(d, prog):
    g, plan, rv, stop = (load(d, k) for k in ("grill", "plan", "review", "stop"))
    return status.stages(g, plan, bool(plan and changed_inputs(d, plan)), rv, stop, prog)


CSS = """
:root{--bg:#fafaf9;--card:#fff;--ink:#1c1917;--mute:#78716c;--line:#e7e5e4;--accent:#2563eb;--ready:#16a34a;
--progress:#2563eb;--cross:#d97706;--cyc:#dc2626;--chip:#f5f5f4}
@media (prefers-color-scheme:dark){:root{--bg:#0c0a09;--card:#1c1917;--ink:#f5f5f4;--mute:#a8a29e;--line:#292524;
--accent:#60a5fa;--ready:#4ade80;--progress:#60a5fa;--cross:#fbbf24;--cyc:#f87171;--chip:#292524}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1200px;margin:0 auto;padding:32px 20px 64px}a{color:var(--accent)}
h1{font-size:26px;margin:4px 0 6px}h2{font-size:19px;margin:36px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.meta{font-size:13px;color:var(--mute)}.mute{color:var(--mute)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}.stat b{display:block;font-size:22px}.stat span{font-size:12px;color:var(--mute)}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0}
.card.alert{border-color:var(--cyc)}.card.alert b{color:var(--cyc)}
.scroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mute);font-weight:600;font-size:12px;text-transform:uppercase}
.pill{display:inline-block;font-size:11.5px;font-weight:600;padding:1px 8px;border-radius:999px;border:1px solid currentColor;white-space:nowrap}
.s-ready{color:var(--ready)}.s-blocked{color:var(--mute)}.s-progress{color:var(--progress)}.s-cross{color:var(--cross)}.s-cyc{color:var(--cyc)}
.sid{font:700 13px ui-monospace,monospace;background:var(--chip);border-radius:6px;padding:1px 7px;white-space:nowrap}
code,.mono{font:12.5px ui-monospace,Menlo,monospace}
details summary{cursor:pointer;color:var(--accent)}
ol.steps{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0;margin:14px 0 12px}
ol.steps li{flex:1 1 150px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:13px}
ol.steps li b{display:block;font-size:14px}
ol.steps li.done{border-color:var(--ready)}ol.steps li.done b{color:var(--ready)}
ol.steps li.in_progress{border-color:var(--progress);border-width:2px}ol.steps li.in_progress b{color:var(--progress)}
ol.steps li.stopped{border-color:var(--cyc);border-width:2px}ol.steps li.stopped b{color:var(--cyc)}
ol.steps li.stale{border-color:var(--cross);border-width:2px;border-style:dashed}ol.steps li.stale b{color:var(--cross)}
ol.steps li.not_started b{color:var(--mute)}
ul.tight{margin:6px 0;padding-left:20px}ul.tight li{margin:2px 0}
footer{margin-top:40px;font-size:12px;color:var(--mute)}
"""

e = lambda x: html.escape("" if x is None else str(x))
STATE_LABEL = {"done": "Done", "in_progress": "In progress", "stopped": "Stopped", "stale": "Stale: run again",
               "not_started": "Not started"}
SEV_PILL = {"blocking": ("Blocking", "s-cyc"), "should": ("Should fix", "s-cross"), "nit": ("Nit", "s-blocked")}
MET_PILL = {"yes": ("Met", "s-ready"), "partial": ("Partial", "s-cross"), "no": ("Not met", "s-cyc")}
VERDICT_PILL = {"approve": ("Approve", "s-ready"), "approve_with_comments": ("Approve with comments", "s-cross"),
                "changes_requested": ("Changes requested", "s-cyc")}


def pill(text, cls):
    return f'<span class="pill {cls}">{e(text)}</span>'


def ids(xs):
    return " ".join(f"<span class='sid'>{e(x)}</span>" for x in (xs or [])) or "—"


def link(url, text, cls=""):
    u = safe_url(url)
    return f'<a class="{cls}" href="{e(u)}">{e(text)}</a>' if u else e(text)


def table(head_cells, rows):
    return ('<div class="scroll"><table><tr>' + "".join(f"<th>{h}</th>" for h in head_cells) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")


def not_yet(what):
    return f"<p class='mute'>{what} not started.</p>"


def render(d, prog):
    work = load(d, "work", required=True)
    g, plan, rv, stop = (load(d, k) for k in ("grill", "plan", "review", "stop"))
    st = stages(d, prog)
    iss, repo = work["issue"], work["issue"]["repo"]
    plan_c = {c["id"]: c for c in plan["commits"]} if plan else {}
    findings = sorted(rv["findings"], key=lambda f: (SEV_ORDER[f["severity"]], f["id"])) if rv else []
    sev_n = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    cov = {c["ac"]: c for c in rv["coverage"]} if rv else {}
    ac = g["acceptance"] if g else []
    done_n, n_c = sum(1 for c in prog["commits"] if c["sha"]), len(plan_c)
    devs = ([(c["id"], x) for c in prog["commits"] if c["sha"] for x in c["deviations"]]
            + [(c["sha"][:7], x) for c in prog["extra"] for x in c["deviations"]])

    o = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>#{e(iss['number'])} {e(iss['title'])}</title><style>{CSS}</style></head><body><main>",
         f'<div class="meta">Shipyard · {e(repo)}</div>',
         f'<h1>{link(iss.get("url"), "#" + str(iss["number"]))} {e(iss["title"])}</h1>',
         f'<div class="meta">Branch <code>{e(work["branch"])}</code> from '
         f'<code>{e(work["base"])}</code> @ {e(work["base_sha"][:7])}</div>']
    if stop:
        o.append(f'<div class="card alert"><b>Stopped.</b> {e(stop["reason"])}</div>')
    o.append('<ol class="steps">' + "".join(
        f'<li class="{s}"><b>{i + 1}. {e(label)}</b><span class="mute">{STATE_LABEL[s]}{" · " + e(det) if det else ""}</span></li>'
        for i, (_, label, s, det) in enumerate(st)) + "</ol>")
    stat = lambda v, label, cls="": f'<div class="stat"><b class="{cls}">{v}</b><span>{label}</span></div>'
    o.append('<div class="grid">' + stat(len(g["decisions"]) if g else 0, "Decisions")
             + stat(f"{done_n}/{n_c}", "Commits done", "s-ready" if n_c and done_n == n_c else "")
             + stat(len(devs), "Deviations", "s-cross" if devs else "")
             + stat(f"{sum(1 for a in ac if cov.get(a['id'], {}).get('met') == 'yes')}/{len(ac)}", "Criteria met")
             + stat(sev_n["blocking"], "Blocking", "s-cyc" if sev_n["blocking"] else "")
             + stat(sev_n["should"], "Should fix", "s-cross" if sev_n["should"] else "")
             + stat(sev_n["nit"], "Nits") + "</div>")

    attn = [f"{pill('Stale', 's-cross')} {e(label)}: an earlier stage changed after it ran. Run it again."
            for _, label, s, _ in st if s == "stale"]
    attn += [f"{pill('Blocking', 's-cyc')} <span class='sid'>{e(f['id'])}</span> {e(f['finding'])}"
             for f in findings if f["severity"] == "blocking"]
    attn += [f"{pill('Deviation', 's-cross')} <span class='sid'>{e(i)}</span> {e(x['what'])}"
             for i, x in devs if x["impact"] == "flag"]
    attn += [f"{pill('Question', 's-progress')} {e(q)}" for q in (rv["questions"] if rv else [])]
    if attn:
        o.append("<h2>Needs your attention</h2><div class='card'><ul class='tight'>" + "".join(f"<li>{x}</li>" for x in attn) + "</ul></div>")

    o.append("<h2>Specification</h2>")
    if g:
        o.append(f'<div class="card"><b>Outcome</b><div>{e(g["outcome"])}</div></div>')
        o.append(table(["ID", "Decision", "Why", "Rejected"], [
            [f"<span class='sid'>{e(x['id'])}</span>", e(x["decision"]), f"<span class='mute'>{e(x['rationale'])}</span>",
             f"<span class='mute'>{e(x['rejected'] or '—')}</span>"] for x in g["decisions"]]))
        o.append("<h2>Acceptance criteria</h2>" + table(["ID", "Criterion", "Proved by", "Review", "Evidence"], [
            [f"<span class='sid'>{e(x['id'])}</span>", e(x["criterion"]), f"<span class='mute'>{e(x['test'])}</span>",
             pill(*MET_PILL[cov[x['id']]['met']]) if x["id"] in cov else "<span class='mute'>Pending</span>",
             f"<span class='mute'>{e(cov.get(x['id'], {}).get('evidence'))}</span>"] for x in ac]))
        for key, label in (("out_of_scope", "Out of scope"), ("risks", "Risks")):
            if g[key]:
                o.append(f"<div class='card'><b>{label}</b><ul class='tight'>" + "".join(f"<li>{e(x)}</li>" for x in g[key]) + "</ul></div>")
    else:
        o.append(not_yet("Grill"))

    o.append("<h2>Commits</h2>")
    if plan:
        if plan.get("approved"):
            o.append("<p class='mute'>Plan approved by the user.</p>")
        sha_link = lambda sha: link(f"https://github.com/{repo}/commit/{sha}", sha[:7], "mono")
        dev_lines = lambda dvs: "".join(f"<div style='font-size:13px'>{pill('Deviated', 's-cross')} {e(dv['what'])}</div>" for dv in dvs)
        rows = []
        for c in prog["commits"]:
            pc, tdd = plan_c[c["id"]], c.get("tdd")
            rows.append([
                f"<span class='sid'>{e(c['id'])}</span>",
                f"<b>{e(pc['title'])}</b><div class='mute' style='font-size:13px'>{e(pc['why'])}</div>"
                + (f"<div class='mono mute'>{e(', '.join(pc['files']))}</div>" if pc["files"] else "")
                + dev_lines(c.get("deviations", [])),
                pill("Committed", "s-ready") if c["sha"] else pill("Planned", "s-blocked"),
                sha_link(c["sha"]) if c["sha"] else "—",
                ids(pc["decisions"]), ids(pc["acceptance"]),
                (pill("Red seen", "s-ready") if tdd == "red-seen" else f"<span class='mute'>{e(tdd)}</span>") if tdd
                else f"<span class='mute'>{e('planned' if pc['tdd'] == 'expected' else pc['tdd'])}</span>",
                e(c.get("reviewed_by") or "—")])
        for c in prog["extra"]:
            rows.append(["—", f"<b>{e(c['subject'])}</b>" + dev_lines(c["deviations"]), pill("Unplanned", "s-cross"),
                         sha_link(c["sha"]), "—", "—", "—", "—"])
        o.append(table(["ID", "Commit", "State", "SHA", "Decisions", "Criteria", "TDD", "Reviewed by"], rows))
        if devs:
            o.append("<h2>Deviations</h2>" + table(["Commit", "What changed", "Why", "Impact"], [
                [f"<span class='sid'>{e(i)}</span>", e(x["what"]), f"<span class='mute'>{e(x['why'])}</span>",
                 pill("Flag", "s-cross") if x["impact"] == "flag" else pill("Minor", "s-blocked")]
                for i, x in devs]))
    else:
        o.append(not_yet("Plan"))

    o.append("<h2>Review</h2>")
    if rv:
        o.append(f'<div class="card">{pill(*VERDICT_PILL[rv["verdict"]])} {e(rv["summary"])}'
                 f'<div class="meta">Range {e(rv["range"]["base_sha"][:7])}..{e(rv["range"]["head_sha"][:7])}</div>'
                 + (f'<div class="mute" style="font-size:13.5px;margin-top:6px"><b>Plan fidelity:</b> {e(rv["plan_fidelity"])}</div>'
                    if rv["plan_fidelity"] else "") + "</div>")
        o.append(table(["ID", "Severity", "Finding", "Where", "Suggestion"], [
            [f"<span class='sid'>{e(f['id'])}</span>",
             pill(*SEV_PILL[f["severity"]]) + f"<div class='mute' style='font-size:12px'>{e(f.get('category'))}</div>",
             e(f["finding"]) + f"<div class='mute' style='font-size:13px'>{e(f.get('evidence'))}</div>",
             f"<span class='mono'>{e(f.get('file') or '—')}{(':' + e(f['line'])) if f.get('line') else ''}"
             f"{(' · ' + e(f['commit'])) if f.get('commit') else ''}</span>",
             f"<span class='mute'>{e(f.get('suggestion') or '—')}</span>"] for f in findings])
                 if findings else "<p class='mute'>No findings.</p>")
    else:
        o.append(not_yet("Review"))

    o.append("<h2>Checks</h2><div class='card'><ul class='tight'>" + "".join(
        f"<li><b>{e(c['name'])}</b> <code>{e(c['cmd'])}</code> <span class='mute'>· {'each commit' if c['when'] == 'commit' else 'at the end'}</span></li>"
        for c in work["checks"]) + "</ul></div>")
    o.append(f"<footer>Shipyard {VERSION}. The review is by a separate agent that saw the plan and the diff, not the "
             "implementer's reasoning. Blocking: fix before merge. Should fix: expected. Nit: optional.</footer></main></body></html>")
    return "\n".join(o)


def write_report(d, prog=None):
    p = os.path.join(d, "report.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(render(d, prog or progress(d)))
    return p


# ---------- CLI ----------

def main():
    ap = argparse.ArgumentParser(prog="shipyard.py", description=f"shipyard {VERSION}")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def sub(name, fn, help_, issue=True):
        p = sp.add_parser(name, help=help_)
        if issue:
            p.add_argument("--issue", type=int, required=True)
        p.set_defaults(fn=fn)
        return p

    p = sub("init", cmd_init, "set up the issue folder and branch (does nothing if work.json exists)")
    p.add_argument("--check", action="append", metavar="NAME=COMMAND")
    p.add_argument("--final-check", action="append", metavar="NAME=COMMAND")
    p.add_argument("--force", action="store_true")
    p = sub("put", cmd_put, "validate and store grill, plan or review JSON")
    p.add_argument("kind", choices=["grill", "plan", "review"])
    p.add_argument("file")
    p.add_argument("--approved", action="store_true", help="plan only: the user approved the plan")
    sub("progress", cmd_progress, "match the branch's commits to the plan through their trailers")
    p = sub("stop", cmd_stop, "record why the implementation stopped, or --clear it")
    p.add_argument("--reason")
    p.add_argument("--commit")
    p.add_argument("--clear", action="store_true")
    sub("packet", cmd_packet, "write review-packet.json for the reviewer")
    sub("status", cmd_status, "print the state of each stage as JSON")
    sub("render", cmd_render, "render report.html again")
    sub("template", cmd_template, "print the JSON format for a file", issue=False).add_argument(
        "kind", choices=list(TEMPLATES))
    a = ap.parse_args()
    try:
        a.fn(a)
    except ShipyardError as ex:
        die(str(ex))


if __name__ == "__main__":
    main()
