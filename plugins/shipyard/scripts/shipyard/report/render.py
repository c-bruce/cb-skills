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
    checked_url = safe_url(url)
    return f'<a class="{css_class}" href="{e(checked_url)}">{e(text)}</a>' if checked_url else e(text)


def table(head_cells, rows):
    return ('<div class="scroll"><table><tr>' + "".join(f"<th>{h}</th>" for h in head_cells) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")


def where(finding):
    return (f"<span class='mono'>{e(finding.get('file') or '—')}"
            f"{(':' + e(finding['line'])) if finding.get('line') else ''}"
            f"{(' · ' + e(finding['commit'])) if finding.get('commit') else ''}</span>")


def state_cell(finding):
    """A closed finding's state, with the user's reason or the reviewer's evidence for it."""
    last_change = finding["history"][-1]
    by = (f" by <span class='sid'>{e(last_change['by'])}</span>"
          if last_change.get("by") and last_change["by"] != "user" else "")
    who = "Your reason" if last_change.get("by") == "user" else f"Round {last_change['round']}"
    return (pill(*STATE_PILL[finding["state"]]) + by
            + f"<div class='mute small'>{e(who)}"
              f"{': ' + e(last_change['note']) if last_change.get('note') else ''}</div>")


def not_yet(what):
    return f"<p class='mute'>{what} not started.</p>"


def bullet_card(label, items):
    return (f"<div class='card'><b>{label}</b><ul class='tight'>"
            + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul></div>")


# The sections of the report. Each returns a list of HTML blocks, empty when it has nothing to show.

def header_section(work, progress, stop):
    issue = work["issue"]
    blocks = [f'<div class="meta">Shipyard · {e(issue["repo"])}</div>',
              f'<h1>{link(issue.get("url"), "#" + str(issue["number"]))} {e(issue["title"])}</h1>',
              f'<div class="meta">Branch <code>{e(work["branch"])}</code> from '
              f'<code>{e(work["base"])}</code> @ {e(progress["base_sha"][:7])}</div>']
    if stop:
        blocks.append(f'<div class="card alert"><b>Stopped.</b> {e(stop["reason"])}</div>')
    return blocks


def stage_steps_section(stage_states):
    return ['<ol class="steps">' + "".join(
        f'<li class="{s}"><b>{i + 1}. {e(label)}</b><span class="mute">{STATE_LABEL[s]}{" · " + e(det) if det else ""}</span></li>'
        for i, (_, label, s, det) in enumerate(stage_states)) + "</ol>"]


def stats_section(spec, progress, deviations, coverage, findings):
    criteria = spec["acceptance"] if spec else []
    done_count = sum(1 for c in progress["commits"] if c["sha"])
    commit_count = len(progress["commits"])
    severity_counts = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    stat = lambda v, label, cls="": f'<div class="stat"><b class="{cls}">{v}</b><span>{label}</span></div>'
    return ['<div class="grid">' + stat(len(spec["decisions"]) if spec else 0, "Decisions")
            + stat(f"{done_count}/{commit_count}", "Commits done",
                   "s-ready" if commit_count and done_count == commit_count else "")
            + stat(len(deviations), "Deviations", "s-cross" if deviations else "")
            + stat(f"{sum(1 for a in criteria if coverage.get(a['id'], {}).get('met') == 'yes')}/{len(criteria)}",
                   "Criteria met")
            + stat(severity_counts["blocking"], "Blocking", "s-cyc" if severity_counts["blocking"] else "")
            + stat(severity_counts["important"], "Important", "s-cross" if severity_counts["important"] else "")
            + stat(severity_counts["nit"], "Nits") + stat(severity_counts["suggestion"], "Suggestions") + "</div>"]


def attention_section(stage_states, findings, deviations, questions):
    items = [f"{pill('Stale', 's-cross')} {e(label)}: an earlier stage changed after it ran. Run it again."
             for _, label, s, _ in stage_states if s == "stale"]
    items += [f"{pill('Blocking', 's-cyc')} <span class='sid'>{e(f['id'])}</span> {e(f['finding'])}"
              for f in findings if f["severity"] == "blocking"]
    items += [f"{pill('Deviation', 's-cross')} <span class='sid'>{e(i)}</span> {lines(x['what'])}"
              for i, x in deviations if x["impact"] == "flag"]
    items += [f"{pill('Question', 's-progress')} {e(q)}" for q in questions]
    if not items:
        return []
    return ["<h2>Needs your attention</h2><div class='card'><ul class='tight'>"
            + "".join(f"<li>{x}</li>" for x in items) + "</ul></div>"]


def specification_section(spec):
    blocks = ["<h2>Specification</h2>"]
    if not spec:
        return blocks + [not_yet("Plan commits")]
    blocks.append(f'<div class="card"><b>Outcome</b><div>{e(spec["outcome"])}</div></div>')
    blocks.append(table(["ID", "Decision", "Why", "Rejected"], [
        [f"<span class='sid'>{e(x['id'])}</span>", e(x["decision"]), f"<span class='mute'>{e(x['why'])}</span>",
         f"<span class='mute'>{e(x['rejected'] or '—')}</span>"] for x in spec["decisions"]]))
    return blocks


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
    blocks = ["<h2>Commits</h2>"]
    if not plan_commits:
        return blocks + [not_yet("Plan commits")]
    if plan_commits["approved"]:
        blocks.append("<p class='mute'>The user approved the specification and the planned commits.</p>")
    planned = {c["id"]: c for c in plan_commits["commits"]}
    sha_link = lambda sha: link(f"https://github.com/{repo}/commit/{sha}", sha[:7], "mono")
    dev_lines = lambda dvs: "".join(f"<div class='small'>{pill('Deviated', 's-cross')} {lines(dv['what'])}</div>" for dv in dvs)
    tdd_cell = lambda tdd: pill("Red seen", "s-ready") if tdd == "red-seen" else f"<span class='mute'>{e(tdd)}</span>"
    rows = []
    for commit in progress["commits"]:
        planned_commit = planned[commit["id"]]
        rows.append([
            f"<span class='sid'>{e(commit['id'])}</span>",
            f"<b>{e(planned_commit['title'])}</b><div class='mute small'>{e(planned_commit['why'])}</div>"
            + (f"<div class='mono mute'>{e(', '.join(planned_commit['files']))}</div>"
               if planned_commit["files"] else "")
            + dev_lines(commit.get("deviations", [])),
            pill("Committed", "s-ready") if commit["sha"] else pill("Planned", "s-blocked"),
            sha_link(commit["sha"]) if commit["sha"] else "—",
            ids(planned_commit["decisions"]), ids(planned_commit["acceptance"]),
            tdd_cell(commit.get("tdd")
                     or ("planned" if planned_commit["tdd"] == "expected" else planned_commit["tdd"])),
            e(commit.get("reviewed_by") or "—")])
    for commit in progress["extra"]:
        fixes = ", ".join(commit["fixes"] + [f"check {x}" for x in commit["fixes_checks"]])
        rows.append(["—", f"<b>{e(commit['subject'])}</b>"
                     + f"<div class='mute small'>Fixes: {e(fixes)}</div>"
                     + dev_lines(commit["deviations"]), pill("Unplanned", "s-cross"),
                     sha_link(commit["sha"]), "—", "—", tdd_cell(commit["tdd"]) if commit["tdd"] else "—",
                     e(commit["reviewed_by"] or "—")])
    rows += [["—", f"<b>{e(c['subject'])}</b>", pill("By hand", "s-cross"), sha_link(c["sha"]), "—", "—", "—", "—"]
             for c in progress["by_hand"]]
    blocks.append(table(["ID", "Commit", "State", "SHA", "Decisions", "Criteria", "TDD", "Reviewed by"], rows))
    return blocks


def deviations_section(deviations):
    if not deviations:
        return []
    return ["<h2>Deviations</h2>" + table(["Commit", "What changed", "Why", "Impact"], [
        [f"<span class='sid'>{e(i)}</span>", lines(x["what"]), lines(x["why"], "lines mute"),
         pill("Flag", "s-cross") if x["impact"] == "flag" else pill("Minor", "s-blocked")]
        for i, x in deviations])]


def review_section(review, findings):
    blocks = ["<h2>Review</h2>"]
    if not review:
        return blocks + [not_yet("Review")]
    last = review["rounds"][-1]
    round_count = len(review["rounds"])
    blocks.append(f'<div class="card">{pill(*VERDICT_PILL[verdict(review)])} {e(last["summary"])}'
                  f'<div class="meta">{f"Round {round_count} · " if round_count > 1 else ""}'
                  f'Range {e(last["range"]["base_sha"][:7])}..{e(last["range"]["head_sha"][:7])}</div>'
                  f'<div class="mute adherence"><b>Plan adherence:</b> {e(last["plan_adherence"])}</div></div>')
    if round_count > 1:
        blocks.append("<div class='card'><ul class='tight'>" + "".join(
            f"<li>Round {r['n']} · <span class='mono'>{e(r['range']['base_sha'][:7])}..{e(r['range']['head_sha'][:7])}</span> "
            f"{pill(*VERDICT_PILL[r['verdict']])}</li>" for r in review["rounds"]) + "</ul></div>")
    blocks.append(table(["ID", "Severity", "Finding", "Where", "Suggestion", "Raised"], [
        [f"<span class='sid'>{e(f['id'])}</span>",
         pill(*SEV_PILL[f["severity"]]) + f"<div class='mute category'>{e(f.get('category'))}</div>",
         e(f["finding"]) + f"<div class='mute small'>{e(f.get('evidence'))}</div>",
         where(f), f"<span class='mute'>{e(f.get('suggestion') or '—')}</span>",
         f"<span class='mute'>round {e(f['raised_in'])}</span>"] for f in findings])
                  if findings else "<p class='mute'>No open findings.</p>")
    closed = sorted((f for f in review["findings"] if f["state"] != "open"), key=lambda f: int(f["id"][1:]))
    if closed:
        blocks.append(f"<details><summary>Closed findings ({len(closed)})</summary>" + table(
            ["ID", "Severity", "Finding", "Where", "State"], [
                [f"<span class='sid'>{e(f['id'])}</span>", pill(*SEV_PILL[f["severity"]]), e(f["finding"]), where(f),
                 state_cell(f)] for f in closed]) + "</details>")
    return blocks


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
    issue = work["issue"]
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
        *commits_section(plan_commits, progress, issue["repo"]),
        *deviations_section(deviations),
        *review_section(review, findings),
        *checks_section(work),
        *footer_section(),
    ]
    return PAGE.substitute(title=f"#{e(issue['number'])} {e(issue['title'])}", css=CSS, body="\n".join(body))
