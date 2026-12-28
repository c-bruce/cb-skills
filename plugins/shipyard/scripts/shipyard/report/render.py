"""Pure: the report's HTML from an issue's stage files and progress. The page shell and the CSS are
in page.html and report.css next to this file."""
import html, os
from string import Template

from .. import VERSION
from ..findings import open_findings, verdict
from ..schemas import SEV_ORDER, safe_url
from ..status import approval_text

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "page.html"), encoding="utf-8") as f:
    PAGE = Template(f.read().rstrip("\n"))
with open(os.path.join(HERE, "report.css"), encoding="utf-8") as f:
    CSS = f.read()

e = lambda x: html.escape("" if x is None else str(x))
STATE_LABEL = {"done": "Done", "in_progress": "In progress", "stopped": "Stopped", "stale": "Stale: run again",
               "not_started": "Not started"}
SEV_PILL = {"blocking": ("Blocking", "s-cyc"), "important": ("Important", "s-cross"), "nit": ("Nit", "s-blocked"),
            "suggestion": ("Suggestion", "s-blocked")}
MET_PILL = {"yes": ("Met", "s-ready"), "partial": ("Partial", "s-cross"), "no": ("Not met", "s-cyc")}
STATE_PILL = {"fixed": ("Fixed", "s-ready"), "superseded": ("Superseded", "s-blocked"), "accepted": ("Accepted", "s-cross")}
VERDICT_PILL = {"approve": ("Approve", "s-ready"), "approve_with_comments": ("Approve with comments", "s-cross"),
                "changes_requested": ("Changes requested", "s-cyc")}


def pill(text, cls):
    return f'<span class="pill {cls}">{e(text)}</span>'


def lines(text, cls="lines"):
    """Text that keeps its line breaks."""
    return f"<span class='{cls}'>{e(text)}</span>"


def ids(xs):
    return " ".join(f"<span class='sid'>{e(x)}</span>" for x in (xs or [])) or "—"


def link(url, text, cls=""):
    u = safe_url(url)
    return f'<a class="{cls}" href="{e(u)}">{e(text)}</a>' if u else e(text)


def table(head_cells, rows):
    return ('<div class="scroll"><table><tr>' + "".join(f"<th>{h}</th>" for h in head_cells) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")


def where(f):
    return (f"<span class='mono'>{e(f.get('file') or '—')}{(':' + e(f['line'])) if f.get('line') else ''}"
            f"{(' · ' + e(f['commit'])) if f.get('commit') else ''}</span>")


def state_cell(f):
    """A closed finding's state, with the user's reason or the reviewer's evidence for it."""
    h = f["history"][-1]
    by = f" by <span class='sid'>{e(h['by'])}</span>" if h.get("by") and h["by"] != "user" else ""
    who = "Your reason" if h.get("by") == "user" else f"Round {h['round']}"
    return (pill(*STATE_PILL[f["state"]]) + by
            + f"<div class='mute small'>{e(who)}{': ' + e(h['note']) if h.get('note') else ''}</div>")


def not_yet(what):
    return f"<p class='mute'>{what} not started.</p>"


def bullet_card(label, xs):
    return f"<div class='card'><b>{label}</b><ul class='tight'>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul></div>"


# The sections of the report. Each returns a list of HTML blocks, empty when it has nothing to show.

def header(work, prog, stop):
    iss = work["issue"]
    o = [f'<div class="meta">Shipyard · {e(iss["repo"])}</div>',
         f'<h1>{link(iss.get("url"), "#" + str(iss["number"]))} {e(iss["title"])}</h1>',
         f'<div class="meta">Branch <code>{e(work["branch"])}</code> from '
         f'<code>{e(work["base"])}</code> @ {e(prog["base_sha"][:7])}</div>']
    if stop:
        o.append(f'<div class="card alert"><b>Stopped.</b> {e(stop["reason"])}</div>')
    return o


def stage_steps(st):
    return ['<ol class="steps">' + "".join(
        f'<li class="{s}"><b>{i + 1}. {e(label)}</b><span class="mute">{STATE_LABEL[s]}{" · " + e(det) if det else ""}</span></li>'
        for i, (_, label, s, det, _) in enumerate(st)) + "</ol>"]


def stats(g, planned_commits, prog, devs, cov, findings):
    ac = g["acceptance"] if g else []
    done_n, n_c = sum(1 for c in prog["commits"] if c["sha"]), len(planned_commits["commits"]) if planned_commits else 0
    sev_n = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    stat = lambda v, label, cls="": f'<div class="stat"><b class="{cls}">{v}</b><span>{label}</span></div>'
    return ['<div class="grid">' + stat(len(g["decisions"]) if g else 0, "Decisions")
            + stat(f"{done_n}/{n_c}", "Commits done", "s-ready" if n_c and done_n == n_c else "")
            + stat(len(devs), "Deviations", "s-cross" if devs else "")
            + stat(f"{sum(1 for a in ac if cov.get(a['id'], {}).get('met') == 'yes')}/{len(ac)}", "Criteria met")
            + stat(sev_n["blocking"], "Blocking", "s-cyc" if sev_n["blocking"] else "")
            + stat(sev_n["important"], "Important", "s-cross" if sev_n["important"] else "")
            + stat(sev_n["nit"], "Nits") + stat(sev_n["suggestion"], "Suggestions") + "</div>"]


def attention(st, findings, devs, questions):
    attn = [f"{pill('Stale', 's-cross')} {e(label)}: an earlier stage changed after it ran. Run it again."
            for _, label, s, _, _ in st if s == "stale"]
    attn += [f"{pill('Blocking', 's-cyc')} <span class='sid'>{e(f['id'])}</span> {e(f['finding'])}"
             for f in findings if f["severity"] == "blocking"]
    attn += [f"{pill('Deviation', 's-cross')} <span class='sid'>{e(i)}</span> {lines(x['what'])}"
             for i, x in devs if x["impact"] == "flag"]
    attn += [f"{pill('Question', 's-progress')} {e(q)}" for q in questions]
    if not attn:
        return []
    return ["<h2>Needs your attention</h2><div class='card'><ul class='tight'>" + "".join(f"<li>{x}</li>" for x in attn) + "</ul></div>"]


def approval(label, approved):
    return f"<p class='mute'>{label} {approval_text(approved)}{' by the user' if approved else ''}.</p>"


def specification(g, approved):
    o = ["<h2>Specification</h2>"]
    if not g:
        return o + [not_yet("Grill")]
    o.append(approval("Grill", approved))
    o.append(f'<div class="card"><b>Outcome</b><div>{e(g["outcome"])}</div></div>')
    o.append(table(["ID", "Decision", "Why", "Rejected"], [
        [f"<span class='sid'>{e(x['id'])}</span>", e(x["decision"]), f"<span class='mute'>{e(x['rationale'])}</span>",
         f"<span class='mute'>{e(x['rejected'] or '—')}</span>"] for x in g["decisions"]]))
    return o


def criteria(g, cov):
    if not g:
        return []
    return ["<h2>Acceptance criteria</h2>" + table(["ID", "Criterion", "Proved by", "Review", "Evidence"], [
        [f"<span class='sid'>{e(x['id'])}</span>", e(x["criterion"]), f"<span class='mute'>{e(x['test'])}</span>",
         pill(*MET_PILL[cov[x['id']]['met']]) if x["id"] in cov else "<span class='mute'>Pending</span>",
         f"<span class='mute'>{e(cov.get(x['id'], {}).get('evidence'))}</span>"] for x in g["acceptance"]])]


def out_of_scope(g):
    return [bullet_card("Out of scope", g["out_of_scope"])] if g and g["out_of_scope"] else []


def risks(g):
    return [bullet_card("Risks", g["risks"])] if g and g["risks"] else []


def commits(planned_commits, approved, prog, repo):
    o = ["<h2>Commits</h2>"]
    if not planned_commits:
        return o + [not_yet("Plan commits")]
    o.append(approval("Planned commits", approved))
    planned_by_id = {c["id"]: c for c in planned_commits["commits"]}
    sha_link = lambda sha: link(f"https://github.com/{repo}/commit/{sha}", sha[:7], "mono")
    dev_lines = lambda dvs: "".join(f"<div class='small'>{pill('Deviated', 's-cross')} {lines(dv['what'])}</div>" for dv in dvs)
    tdd_cell = lambda tdd: pill("Red seen", "s-ready") if tdd == "red-seen" else f"<span class='mute'>{e(tdd)}</span>"
    rows = []
    for c in prog["commits"]:
        pc = planned_by_id[c["id"]]
        rows.append([
            f"<span class='sid'>{e(c['id'])}</span>",
            f"<b>{e(pc['title'])}</b><div class='mute small'>{e(pc['why'])}</div>"
            + (f"<div class='mono mute'>{e(', '.join(pc['files']))}</div>" if pc["files"] else "")
            + dev_lines(c.get("deviations", [])),
            pill("Committed", "s-ready") if c["sha"] else pill("Planned", "s-blocked"),
            sha_link(c["sha"]) if c["sha"] else "—",
            ids(pc["decisions"]), ids(pc["acceptance"]),
            tdd_cell(c.get("tdd") or ("planned" if pc["tdd"] == "expected" else pc["tdd"])),
            e(c.get("reviewed_by") or "—")])
    for c in prog["extra"]:
        fixes = ", ".join(c["fixes"] + [f"check {x}" for x in c["fixes_checks"]])
        rows.append(["—", f"<b>{e(c['subject'])}</b>"
                     + f"<div class='mute small'>Fixes: {e(fixes)}</div>"
                     + dev_lines(c["deviations"]), pill("Unplanned", "s-cross"),
                     sha_link(c["sha"]), "—", "—", tdd_cell(c["tdd"]) if c["tdd"] else "—",
                     e(c["reviewed_by"] or "—")])
    rows += [["—", f"<b>{e(c['subject'])}</b>", pill("By hand", "s-cross"), sha_link(c["sha"]), "—", "—", "—", "—"]
             for c in prog["by_hand"]]
    o.append(table(["ID", "Commit", "State", "SHA", "Decisions", "Criteria", "TDD", "Reviewed by"], rows))
    return o


def deviations(planned_commits, devs):
    if not planned_commits or not devs:
        return []
    return ["<h2>Deviations</h2>" + table(["Commit", "What changed", "Why", "Impact"], [
        [f"<span class='sid'>{e(i)}</span>", lines(x["what"]), lines(x["why"], "lines mute"),
         pill("Flag", "s-cross") if x["impact"] == "flag" else pill("Minor", "s-blocked")]
        for i, x in devs])]


def review(rv, findings):
    o = ["<h2>Review</h2>"]
    if not rv:
        return o + [not_yet("Review")]
    last = rv["rounds"][-1]
    n = len(rv["rounds"])
    o.append(f'<div class="card">{pill(*VERDICT_PILL[verdict(rv)])} {e(last["summary"])}'
             f'<div class="meta">{f"Round {n} · " if n > 1 else ""}'
             f'Range {e(last["range"]["base_sha"][:7])}..{e(last["range"]["head_sha"][:7])}</div>'
             f'<div class="mute adherence"><b>Plan adherence:</b> {e(last["plan_adherence"])}</div></div>')
    if n > 1:
        o.append("<div class='card'><ul class='tight'>" + "".join(
            f"<li>Round {r['n']} · <span class='mono'>{e(r['range']['base_sha'][:7])}..{e(r['range']['head_sha'][:7])}</span> "
            f"{pill(*VERDICT_PILL[r['verdict']])}</li>" for r in rv["rounds"]) + "</ul></div>")
    o.append(table(["ID", "Severity", "Finding", "Where", "Suggestion", "Raised"], [
        [f"<span class='sid'>{e(f['id'])}</span>",
         pill(*SEV_PILL[f["severity"]]) + f"<div class='mute category'>{e(f.get('category'))}</div>",
         e(f["finding"]) + f"<div class='mute small'>{e(f.get('evidence'))}</div>",
         where(f), f"<span class='mute'>{e(f.get('suggestion') or '—')}</span>",
         f"<span class='mute'>round {e(f['raised_in'])}</span>"] for f in findings])
             if findings else "<p class='mute'>No open findings.</p>")
    closed = sorted((f for f in rv["findings"] if f["state"] != "open"), key=lambda f: int(f["id"][1:]))
    if closed:
        o.append(f"<details><summary>Closed findings ({len(closed)})</summary>" + table(
            ["ID", "Severity", "Finding", "Where", "State"], [
                [f"<span class='sid'>{e(f['id'])}</span>", pill(*SEV_PILL[f["severity"]]), e(f["finding"]), where(f),
                 state_cell(f)] for f in closed]) + "</details>")
    return o


def checks(work):
    return ["<h2>Checks</h2><div class='card'><ul class='tight'>" + "".join(
        f"<li><b>{e(c['name'])}</b> <code>{e(c['cmd'])}</code> <span class='mute'>· {'each commit' if c['when'] == 'commit' else 'at the end'}</span></li>"
        for c in work["checks"]) + "</ul></div>"]


def footer():
    return [f"<footer>Shipyard {VERSION}. The review is by a separate agent that saw the planned commits and the diff, not the "
            "implementer's reasoning. Blocking: fix before merge. Important: a fix is expected. Nit and suggestion: optional.</footer>"]


def render(files, prog, st):
    """files: the issue's stage files by kind (work, grill, plan-commits, review, stop; None if absent).
    prog: the `sy progress` result. st: the stage states from status.stages."""
    work, g, planned_commits, rv, stop = (files.get(k) for k in ("work", "grill", "plan-commits", "review", "stop"))
    iss = work["issue"]
    last = rv["rounds"][-1] if rv else None
    findings = sorted(open_findings(rv), key=lambda f: (SEV_ORDER[f["severity"]], f["id"])) if rv else []
    cov = {c["ac"]: c for c in last["coverage"]} if rv else {}
    devs = ([(c["id"], x) for c in prog["commits"] if c["sha"] for x in c["deviations"]]
            + [(c["sha"][:7], x) for c in prog["extra"] for x in c["deviations"]])

    approved = {key: ok for key, *_, ok in st}

    body = [
        *header(work, prog, stop),
        *stage_steps(st),
        *stats(g, planned_commits, prog, devs, cov, findings),
        *attention(st, findings, devs, last["questions"] if rv else []),
        *specification(g, approved["grill"]),
        *criteria(g, cov),
        *out_of_scope(g),
        *risks(g),
        *commits(planned_commits, approved["plan-commits"], prog, iss["repo"]),
        *deviations(planned_commits, devs),
        *review(rv, findings),
        *checks(work),
        *footer(),
    ]
    return PAGE.substitute(title=f"#{e(iss['number'])} {e(iss['title'])}", css=CSS, body="\n".join(body))
