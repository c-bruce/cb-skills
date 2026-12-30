"""Pure: the report's HTML from an issue's stage files and progress. The page shell and the CSS are
in page.html and report.css next to this file."""
import html, os
from string import Template

from .. import VERSION
from ..findings import open_findings, verdict
from ..schemas import SEV_ORDER, safe_url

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


def pill(text, css_class):
    return f'<span class="pill {css_class}">{e(text)}</span>'


def lines(text, css_class="lines"):
    """Text that keeps its line breaks."""
    return f"<span class='{css_class}'>{e(text)}</span>"


def ids(items):
    return " ".join(f"<span class='sid'>{e(x)}</span>" for x in (items or [])) or "—"


def link(url, text, css_class=""):
    u = safe_url(url)
    return f'<a class="{css_class}" href="{e(u)}">{e(text)}</a>' if u else e(text)


def table(head_cells, rows):
    return ('<div class="scroll"><table><tr>' + "".join(f"<th>{h}</th>" for h in head_cells) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")


def where(finding):
    return (f"<span class='mono'>{e(finding.get('file') or '—')}"
            f"{(':' + e(finding['line'])) if finding.get('line') else ''}"
            f"{(' · ' + e(finding['commit'])) if finding.get('commit') else ''}</span>")


def state_cell(finding):
    """A closed finding's state, with the user's reason or the reviewer's evidence for it."""
    h = finding["history"][-1]
    by = f" by <span class='sid'>{e(h['by'])}</span>" if h.get("by") and h["by"] != "user" else ""
    who = "Your reason" if h.get("by") == "user" else f"Round {h['round']}"
    return (pill(*STATE_PILL[finding["state"]]) + by
            + f"<div class='mute small'>{e(who)}{': ' + e(h['note']) if h.get('note') else ''}</div>")


def not_yet(what):
    return f"<p class='mute'>{what} not started.</p>"


def bullet_card(label, items):
    return (f"<div class='card'><b>{label}</b><ul class='tight'>"
            + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul></div>")


# The sections of the report. Each returns a list of HTML blocks, empty when it has nothing to show.

def header_section(work, progress, stop):
    iss = work["issue"]
    o = [f'<div class="meta">Shipyard · {e(iss["repo"])}</div>',
         f'<h1>{link(iss.get("url"), "#" + str(iss["number"]))} {e(iss["title"])}</h1>',
         f'<div class="meta">Branch <code>{e(work["branch"])}</code> from '
         f'<code>{e(work["base"])}</code> @ {e(progress["base_sha"][:7])}</div>']
    if stop:
        o.append(f'<div class="card alert"><b>Stopped.</b> {e(stop["reason"])}</div>')
    return o


def stage_steps_section(stage_states):
    return ['<ol class="steps">' + "".join(
        f'<li class="{s}"><b>{i + 1}. {e(label)}</b><span class="mute">{STATE_LABEL[s]}{" · " + e(det) if det else ""}</span></li>'
        for i, (_, label, s, det) in enumerate(stage_states)) + "</ol>"]


def stats_section(spec, progress, deviations, coverage, findings):
    ac = spec["acceptance"] if spec else []
    done_n, n_c = sum(1 for c in progress["commits"] if c["sha"]), len(progress["commits"])
    sev_n = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    stat = lambda v, label, cls="": f'<div class="stat"><b class="{cls}">{v}</b><span>{label}</span></div>'
    return ['<div class="grid">' + stat(len(spec["decisions"]) if spec else 0, "Decisions")
            + stat(f"{done_n}/{n_c}", "Commits done", "s-ready" if n_c and done_n == n_c else "")
            + stat(len(deviations), "Deviations", "s-cross" if deviations else "")
            + stat(f"{sum(1 for a in ac if coverage.get(a['id'], {}).get('met') == 'yes')}/{len(ac)}", "Criteria met")
            + stat(sev_n["blocking"], "Blocking", "s-cyc" if sev_n["blocking"] else "")
            + stat(sev_n["important"], "Important", "s-cross" if sev_n["important"] else "")
            + stat(sev_n["nit"], "Nits") + stat(sev_n["suggestion"], "Suggestions") + "</div>"]


def attention_section(stage_states, findings, deviations, questions):
    attn = [f"{pill('Stale', 's-cross')} {e(label)}: an earlier stage changed after it ran. Run it again."
            for _, label, s, _ in stage_states if s == "stale"]
    attn += [f"{pill('Blocking', 's-cyc')} <span class='sid'>{e(f['id'])}</span> {e(f['finding'])}"
             for f in findings if f["severity"] == "blocking"]
    attn += [f"{pill('Deviation', 's-cross')} <span class='sid'>{e(i)}</span> {lines(x['what'])}"
             for i, x in deviations if x["impact"] == "flag"]
    attn += [f"{pill('Question', 's-progress')} {e(q)}" for q in questions]
    if not attn:
        return []
    return ["<h2>Needs your attention</h2><div class='card'><ul class='tight'>" + "".join(f"<li>{x}</li>" for x in attn) + "</ul></div>"]


def specification_section(spec):
    o = ["<h2>Specification</h2>"]
    if not spec:
        return o + [not_yet("Plan commits")]
    o.append(f'<div class="card"><b>Outcome</b><div>{e(spec["outcome"])}</div></div>')
    o.append(table(["ID", "Decision", "Why", "Rejected"], [
        [f"<span class='sid'>{e(x['id'])}</span>", e(x["decision"]), f"<span class='mute'>{e(x['why'])}</span>",
         f"<span class='mute'>{e(x['rejected'] or '—')}</span>"] for x in spec["decisions"]]))
    return o


def criteria_section(spec, coverage):
    if not spec:
        return []
    return ["<h2>Acceptance criteria</h2>" + table(["ID", "Criterion", "Proved by", "Review", "Evidence"], [
        [f"<span class='sid'>{e(x['id'])}</span>", e(x["criterion"]), f"<span class='mute'>{e(x['test'])}</span>",
         pill(*MET_PILL[coverage[x['id']]['met']]) if x["id"] in coverage else "<span class='mute'>Pending</span>",
         f"<span class='mute'>{e(coverage.get(x['id'], {}).get('evidence'))}</span>"] for x in spec["acceptance"]])]


def out_of_scope_section(spec):
    return [bullet_card("Out of scope", spec["out_of_scope"])] if spec and spec["out_of_scope"] else []


def risks_section(spec):
    return [bullet_card("Risks", spec["risks"])] if spec and spec["risks"] else []


def commits_section(plan_commits, progress, repo):
    o = ["<h2>Commits</h2>"]
    if not plan_commits:
        return o + [not_yet("Plan commits")]
    if plan_commits["approved"]:
        o.append("<p class='mute'>The user approved the specification and the planned commits.</p>")
    planned = {c["id"]: c for c in plan_commits["commits"]}
    sha_link = lambda sha: link(f"https://github.com/{repo}/commit/{sha}", sha[:7], "mono")
    dev_lines = lambda dvs: "".join(f"<div class='small'>{pill('Deviated', 's-cross')} {lines(dv['what'])}</div>" for dv in dvs)
    tdd_cell = lambda tdd: pill("Red seen", "s-ready") if tdd == "red-seen" else f"<span class='mute'>{e(tdd)}</span>"
    rows = []
    for c in progress["commits"]:
        pc = planned[c["id"]]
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
    for c in progress["extra"]:
        fixes = ", ".join(c["fixes"] + [f"check {x}" for x in c["fixes_checks"]])
        rows.append(["—", f"<b>{e(c['subject'])}</b>"
                     + f"<div class='mute small'>Fixes: {e(fixes)}</div>"
                     + dev_lines(c["deviations"]), pill("Unplanned", "s-cross"),
                     sha_link(c["sha"]), "—", "—", tdd_cell(c["tdd"]) if c["tdd"] else "—",
                     e(c["reviewed_by"] or "—")])
    rows += [["—", f"<b>{e(c['subject'])}</b>", pill("By hand", "s-cross"), sha_link(c["sha"]), "—", "—", "—", "—"]
             for c in progress["by_hand"]]
    o.append(table(["ID", "Commit", "State", "SHA", "Decisions", "Criteria", "TDD", "Reviewed by"], rows))
    return o


def deviations_section(deviations):
    if not deviations:
        return []
    return ["<h2>Deviations</h2>" + table(["Commit", "What changed", "Why", "Impact"], [
        [f"<span class='sid'>{e(i)}</span>", lines(x["what"]), lines(x["why"], "lines mute"),
         pill("Flag", "s-cross") if x["impact"] == "flag" else pill("Minor", "s-blocked")]
        for i, x in deviations])]


def review_section(review, findings):
    o = ["<h2>Review</h2>"]
    if not review:
        return o + [not_yet("Review")]
    last = review["rounds"][-1]
    n = len(review["rounds"])
    o.append(f'<div class="card">{pill(*VERDICT_PILL[verdict(review)])} {e(last["summary"])}'
             f'<div class="meta">{f"Round {n} · " if n > 1 else ""}'
             f'Range {e(last["range"]["base_sha"][:7])}..{e(last["range"]["head_sha"][:7])}</div>'
             f'<div class="mute adherence"><b>Plan adherence:</b> {e(last["plan_adherence"])}</div></div>')
    if n > 1:
        o.append("<div class='card'><ul class='tight'>" + "".join(
            f"<li>Round {r['n']} · <span class='mono'>{e(r['range']['base_sha'][:7])}..{e(r['range']['head_sha'][:7])}</span> "
            f"{pill(*VERDICT_PILL[r['verdict']])}</li>" for r in review["rounds"]) + "</ul></div>")
    o.append(table(["ID", "Severity", "Finding", "Where", "Suggestion", "Raised"], [
        [f"<span class='sid'>{e(f['id'])}</span>",
         pill(*SEV_PILL[f["severity"]]) + f"<div class='mute category'>{e(f.get('category'))}</div>",
         e(f["finding"]) + f"<div class='mute small'>{e(f.get('evidence'))}</div>",
         where(f), f"<span class='mute'>{e(f.get('suggestion') or '—')}</span>",
         f"<span class='mute'>round {e(f['raised_in'])}</span>"] for f in findings])
             if findings else "<p class='mute'>No open findings.</p>")
    closed = sorted((f for f in review["findings"] if f["state"] != "open"), key=lambda f: int(f["id"][1:]))
    if closed:
        o.append(f"<details><summary>Closed findings ({len(closed)})</summary>" + table(
            ["ID", "Severity", "Finding", "Where", "State"], [
                [f"<span class='sid'>{e(f['id'])}</span>", pill(*SEV_PILL[f["severity"]]), e(f["finding"]), where(f),
                 state_cell(f)] for f in closed]) + "</details>")
    return o


def checks_section(work):
    return ["<h2>Checks</h2><div class='card'><ul class='tight'>" + "".join(
        f"<li><b>{e(c['name'])}</b> <code>{e(c['cmd'])}</code> <span class='mute'>· {'each commit' if c['when'] == 'commit' else 'at the end'}</span></li>"
        for c in work["checks"]) + "</ul></div>"]


def footer_section():
    return [f"<footer>Shipyard {VERSION}. The review is by a separate agent that saw the specification, the planned "
            "commits and the diff, not the implementer's reasoning. Blocking: fix before merge. Important: a fix is "
            "expected. Nit and suggestion: optional.</footer>"]


def render(files, progress, stage_states):
    """files: the issue's stage files by kind (work, plan-commits, review, stop; None if absent).
    progress: the `sy progress` result. stage_states: the stage states from status.stages."""
    work, plan_commits, review, stop = (files.get(k) for k in ("work", "plan-commits", "review", "stop"))
    spec = plan_commits["spec"] if plan_commits else None
    iss = work["issue"]
    last = review["rounds"][-1] if review else None
    findings = sorted(open_findings(review), key=lambda f: (SEV_ORDER[f["severity"]], f["id"])) if review else []
    coverage = {c["ac"]: c for c in last["coverage"]} if review else {}
    deviations = ([(c["id"], x) for c in progress["commits"] if c["sha"] for x in c["deviations"]]
                  + [(c["sha"][:7], x) for c in progress["extra"] for x in c["deviations"]])

    body = [
        *header_section(work, progress, stop),
        *stage_steps_section(stage_states),
        *stats_section(spec, progress, deviations, coverage, findings),
        *attention_section(stage_states, findings, deviations, last["questions"] if review else []),
        *specification_section(spec),
        *criteria_section(spec, coverage),
        *out_of_scope_section(spec),
        *risks_section(spec),
        *commits_section(plan_commits, progress, iss["repo"]),
        *deviations_section(deviations),
        *review_section(review, findings),
        *checks_section(work),
        *footer_section(),
    ]
    return PAGE.substitute(title=f"#{e(iss['number'])} {e(iss['title'])}", css=CSS, body="\n".join(body))
