#!/usr/bin/env python3
"""shipyard: stage files, report and GitHub helper for the shipyard plugin.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, fcntl, hashlib, html, json, os, re, subprocess, sys
from contextlib import contextmanager

VERSION = "1.3.0"
CONFIG = ".shipyard.json"
FOLDER = ".shipyard"
SCHEMA = {k: f"shipyard/{k}@1" for k in ("work", "grill", "plan", "review", "stop")}
SEV_ORDER = {"blocking": 0, "should": 1, "nit": 2}
VERDICTS = ("approve", "approve_with_comments", "changes_requested")

RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_URL = re.compile(r"^https://github\.com/[A-Za-z0-9_.\-/]+(#[A-Za-z0-9_-]+)?$")
RE_ID = {p: re.compile(rf"^{p}\d+$") for p in ("D", "AC", "C", "R")}
RE_CHECK = re.compile(r"^[\w-]+$")
RE_DEV = re.compile(r"^(minor|flag): (.+?) Why: (.+)$")

TEMPLATES = {
    "grill": {
        "outcome": "One sentence: what is true when the issue is complete.",
        "decisions": [{"id": "D1", "decision": "...", "rationale": "...", "rejected": "Alternatives not accepted, or null"}],
        "acceptance": [{"id": "AC1", "criterion": "...", "test": "The test that proves it, e.g. file > test name"}],
        "out_of_scope": ["..."],
        "risks": ["..."],
    },
    "plan": {"commits": [{"id": "C1", "title": "...", "why": "...", "files": ["path"], "decisions": ["D1"],
                          "acceptance": ["AC1"], "tdd": "expected | n/a: <reason>"}]},
    "review": {
        "verdict": "approve | approve_with_comments | changes_requested",
        "summary": "Two or three sentences.",
        "plan_fidelity": "One or two sentences, or null if there is no plan.",
        "coverage": [{"ac": "AC1", "met": "yes | partial | no", "evidence": "..."}],
        "findings": [{"id": "R1", "severity": "blocking | should | nit",
                      "category": "correctness | decision | scope | tests | health | security | other",
                      "file": "path", "line": 0, "commit": "C1 or null", "ac": "AC1 or null",
                      "finding": "...", "evidence": "...",
                      "suggestion": "..."}],
        "questions": ["Decisions that only the user can make."],
    },
}


# ---------- basics ----------

def die(msg):
    sys.exit(f"shipyard: {msg}")


def run(args, check=True):
    p = subprocess.run(args, capture_output=True, text=True)
    if check and p.returncode != 0:
        die(f"{' '.join(args[:3])} failed: {(p.stderr or p.stdout).strip()[:500]}")
    return p.stdout.strip()


def repo_root():
    return run(["git", "rev-parse", "--show-toplevel"])


def issue_dir(n):
    return os.path.join(repo_root(), FOLDER, str(n))


def head():
    return run(["git", "rev-parse", "HEAD"])


def tree_clean():
    return run(["git", "status", "--porcelain"]) == ""


def changed_files():
    return [x.split(None, 1)[1] for x in run(["git", "status", "--porcelain"]).splitlines() if x.strip()]


def safe_url(u):
    return u if isinstance(u, str) and RE_URL.match(u) else None


def slug(title):
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return s or "issue"


def file_hash(d, kind):
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        return "sha256:" + hashlib.sha256(f.read()).hexdigest()


@contextmanager
def locked(d):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, ".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as ex:
        die(f"cannot read {path}: {ex}")


def load(d, kind, required=False):
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        if required:
            die(f"{kind}.json does not exist; run the earlier stage first")
        return None
    data = read_json(p)
    if data.get("schema") != SCHEMA[kind]:
        die(f"{kind}.json has schema {data.get('schema')!r}; this version (shipyard {VERSION}) reads {SCHEMA[kind]}")
    return data


def input_hashes(d, kinds):
    return {f"{k}.json": h for k in kinds if (h := file_hash(d, k))}


def save(d, kind, data, inputs=None):
    """Write a stage file atomically and render the report. inputs: the stage kinds it was made from."""
    data = {"schema": SCHEMA[kind], **{k: v for k, v in data.items() if k != "schema"}}
    if inputs is not None:
        data["inputs"] = input_hashes(d, inputs)
    tmp = os.path.join(d, f"{kind}.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, os.path.join(d, f"{kind}.json"))
    write_report(d)


def need(obj, keys, where):
    if not isinstance(obj, dict):
        die(f"{where} must be an object")
    missing = [k for k in keys if k not in obj]
    if missing:
        die(f"{where} is missing: {', '.join(missing)}")


def check_ids(items, prefix, where):
    if not isinstance(items, list):
        die(f"{where} must be a list")
    seen = set()
    for it in items:
        i = it.get("id") if isinstance(it, dict) else None
        if not isinstance(i, str) or not RE_ID[prefix].match(i) or i in seen:
            die(f"{where}: bad or duplicate id {i!r} (use {prefix}1, {prefix}2, ...)")
        seen.add(i)
    return seen


# ---------- validation ----------

def validate_grill(g):
    need(g, ["outcome", "decisions", "acceptance", "out_of_scope", "risks"], "grill (the grill must cover all)")
    if not g["outcome"] or not g["decisions"] or not g["acceptance"]:
        die("grill needs an outcome, one or more decisions and one or more criteria")
    check_ids(g["decisions"], "D", "decisions")
    check_ids(g["acceptance"], "AC", "acceptance")
    for x in g["decisions"]:
        need(x, ["decision", "rationale", "rejected"], f"decision {x['id']}")
    for x in g["acceptance"]:
        need(x, ["criterion", "test"], f"criterion {x['id']}")


def validate_plan(p, g):
    need(p, ["commits"], "plan")
    if not p["commits"]:
        die("plan needs one or more commits")
    check_ids(p["commits"], "C", "commits")
    d_ids, a_ids = {x["id"] for x in g["decisions"]}, {x["id"] for x in g["acceptance"]}
    for c in p["commits"]:
        need(c, ["title", "why", "files", "decisions", "acceptance", "tdd"], f"commit {c['id']}")
        if not (c["tdd"] == "expected" or str(c["tdd"]).startswith("n/a:")):
            die(f"commit {c['id']}: tdd must be expected or 'n/a: <reason>'")
        bad = [x for x in c["decisions"] if x not in d_ids] + [x for x in c["acceptance"] if x not in a_ids]
        if bad:
            die(f"commit {c['id']} refers to unknown ids: {', '.join(bad)}")
    covered = {x for c in p["commits"] for x in c["decisions"] + c["acceptance"]}
    if (d_ids | a_ids) - covered:
        die(f"no commit covers: {', '.join(sorted((d_ids | a_ids) - covered))}")


def validate_review(r, plan, grill):
    need(r, ["verdict", "summary", "plan_fidelity", "coverage", "findings", "questions"], "review")
    if r["verdict"] not in VERDICTS:
        die(f"verdict must be one of {', '.join(VERDICTS)}")
    check_ids(r["findings"], "R", "findings")
    c_ids = {c["id"] for c in plan["commits"]} if plan else set()
    for f in r["findings"]:
        need(f, ["severity", "finding"], f"finding {f['id']}")
        if f["severity"] not in SEV_ORDER:
            die(f"finding {f['id']}: severity must be blocking, should or nit")
        if f.get("commit") and f["commit"] not in c_ids:
            die(f"finding {f['id']}: commit {f['commit']} is not in the plan")
    for c in r["coverage"]:
        if not isinstance(c.get("ac"), str):
            die("each coverage entry needs an ac, for example AC1")
        if c.get("met") not in ("yes", "partial", "no"):
            die(f"coverage {c.get('ac')}: met must be yes, partial or no")
    if grill:
        want, got = [x["id"] for x in grill["acceptance"]], [c.get("ac") for c in r["coverage"]]
        if sorted(got) != sorted(want):
            die(f"coverage needs one entry for each criterion: {', '.join(want)}; got {', '.join(map(str, got)) or 'none'}")
        for f in r["findings"]:
            if f.get("ac") and f["ac"] not in want:
                die(f"finding {f['id']}: {f['ac']} is not a criterion in the grill")
        for c in r["coverage"]:
            sevs = {f["severity"] for f in r["findings"] if f.get("ac") == c["ac"]}
            if c["met"] == "no" and "blocking" not in sevs:
                die(f'coverage {c["ac"]} is not met, so it needs a blocking finding with "ac": "{c["ac"]}"')
            if c["met"] == "partial" and not sevs & {"blocking", "should"}:
                die(f'coverage {c["ac"]} is partial, so it needs a blocking or should finding with "ac": "{c["ac"]}"')
    if any(f["severity"] == "blocking" for f in r["findings"]) and r["verdict"] != "changes_requested":
        die("a blocking finding needs verdict changes_requested")


# ---------- commands ----------

def parse_checks(items, when):
    out = []
    for c in items or []:
        name, sep, cmd = c.partition("=")
        if not sep or not RE_CHECK.match(name) or not cmd.strip():
            die(f"a check must be NAME=COMMAND, got {c!r}")
        out.append({"name": name, "cmd": cmd.strip(), "when": when})
    return out


def config_checks(root):
    p = os.path.join(root, CONFIG)
    if not os.path.exists(p):
        return []
    cfg = read_json(p)
    if not isinstance(cfg, dict) or set(cfg) - {"checks"}:
        die(f"{CONFIG} may only have the key checks")
    for c in cfg.get("checks", []):
        if not (isinstance(c, dict) and RE_CHECK.match(str(c.get("name"))) and isinstance(c.get("cmd"), str)
                and c.get("when", "commit") in ("commit", "final")):
            die(f"{CONFIG}: each check needs name, cmd and an optional when (commit or final)")
    return [{"name": c["name"], "cmd": c["cmd"], "when": c.get("when", "commit")} for c in cfg.get("checks", [])]


def cmd_init(a):
    root, d = repo_root(), issue_dir(a.issue)
    if os.path.exists(os.path.join(d, "work.json")) and not a.force:
        print(os.path.join(d, "work.json"))
        return
    run(["gh", "auth", "status"])
    if not tree_clean():
        die("the working tree is not clean; commit or stash first")
    iss = json.loads(run(["gh", "issue", "view", str(a.issue), "--json", "number,title,url"]))
    rv = json.loads(run(["gh", "repo", "view", "--json", "nameWithOwner,defaultBranchRef"]))
    repo, base = rv["nameWithOwner"], rv["defaultBranchRef"]["name"]
    if not RE_REPO.match(repo):
        die(f"unexpected repo name {repo!r}")
    checks = {c["name"]: c for c in config_checks(root) + parse_checks(a.check, "commit") + parse_checks(a.final_check, "final")}
    if not any(c["when"] == "commit" for c in checks.values()):
        die(f"give one or more --check NAME=COMMAND, or add checks to {CONFIG}")
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if branch == base:
        branch = f"{a.issue}-{slug(iss['title'])}"
        run(["git", "switch", "-c", branch])
    run(["git", "fetch", "origin", base], check=False)
    base_sha = run(["git", "merge-base", "HEAD", f"origin/{base}"], check=False) or run(["git", "merge-base", "HEAD", base])
    excl = os.path.abspath(run(["git", "rev-parse", "--git-path", "info/exclude"]))
    os.makedirs(os.path.dirname(excl), exist_ok=True)
    lines = open(excl, encoding="utf-8").read().splitlines() if os.path.exists(excl) else []
    if f"{FOLDER}/" not in lines:
        with open(excl, "a", encoding="utf-8") as f:
            f.write(f"\n{FOLDER}/\n")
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
            if head() != pkt["range"]["head_sha"]:
                die(f"HEAD moved during the review: the packet is for {pkt['range']['head_sha'][:7]}, HEAD is now "
                    f"{head()[:7]}. The review does not cover the new commits; tell the user")
            if not tree_clean():
                files = changed_files()
                die(f"the working tree changed during the review: {', '.join(files[:10])}"
                    + (f" and {len(files) - 10} more" if len(files) > 10 else "")
                    + ". If the checks wrote all of these files, restore or delete them and run this command again; otherwise tell the user")
            validate_review(data, pkt.get("plan"), pkt.get("grill"))
            keep = {k: data[k] for k in TEMPLATES["review"]}
            save(d, "review", {"range": pkt["range"], **keep})
    print(os.path.join(d, f"{a.kind}.json"))


def git_commits(base):
    """Each commit after base, oldest first, with its subject and trailers (keys in lower case)."""
    out = run(["git", "log", "--reverse", "--format=%H%x1f%s%x1f%(trailers:only,unfold)%x1e", f"{base}..HEAD"])
    commits = []
    for rec in out.split("\x1e"):
        if not rec.strip():
            continue
        sha, subject, tr = rec.strip("\n").split("\x1f")
        trailers = {}
        for line in tr.splitlines():
            k, sep, v = line.partition(":")
            if sep:
                trailers.setdefault(k.strip().lower(), []).append(v.strip())
        commits.append({"sha": sha, "subject": subject, "trailers": trailers})
    return commits


def progress(d):
    """Match the commits on the branch to the plan through their Plan:, TDD:, Deviation: and Reviewed-by: trailers."""
    work, plan = load(d, "work", required=True), load(d, "plan")
    out = {"head": head(), "next": None, "commits": [], "extra": [], "errors": []}
    if not plan:
        return out
    order = [c["id"] for c in plan["commits"]]
    got, errors = {}, out["errors"]
    for c in git_commits(work["base_sha"]):
        t, at = c["trailers"], f"{c['sha'][:7]} {c['subject']!r}"
        devs = []
        for v in t.get("deviation", []):
            m = RE_DEV.match(v)
            if m:
                devs.append({"impact": m[1], "what": m[2], "why": m[3]})
            else:
                errors.append(f"{at}: a Deviation: trailer must be '<minor|flag>: <what> Why: <why>', not {v!r}")
        ids = t.get("plan", [])
        if not ids:
            if not devs:
                errors.append(f"{at} has no Plan: trailer, so it needs a Deviation: trailer that says why it exists")
            out["extra"].append({"sha": c["sha"], "subject": c["subject"], "deviations": devs})
            continue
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
        tdd = (t.get("tdd") or [""])[0]
        if not (tdd == "red-seen" or (tdd.startswith("n/a:") and len(tdd) > 5)):
            errors.append(f"{at}: the TDD: trailer must be red-seen or 'n/a: <reason>'")
        got[cid] = {"id": cid, "sha": c["sha"], "subject": c["subject"], "tdd": tdd or None, "deviations": devs,
                    "reviewed_by": (t.get("reviewed-by") or [None])[0]}
    out["commits"] = [got.get(cid, {"id": cid, "sha": None}) for cid in order]
    out["next"] = next((c["id"] for c in out["commits"] if not c["sha"]), None)
    return out


def cmd_progress(a):
    d = issue_dir(a.issue)
    with locked(d):
        prog = progress(d)
        write_report(d, prog)
    print(json.dumps(prog, indent=2))
    if prog["errors"]:
        die(f"{len(prog['errors'])} problem(s) in the commit trailers; see errors")


def cmd_stop(a):
    d = issue_dir(a.issue)
    with locked(d):
        plan = load(d, "plan", required=True)
        p = os.path.join(d, "stop.json")
        if a.clear:
            if os.path.exists(p):
                os.remove(p)
                write_report(d)
            return
        if not a.reason:
            die("give --reason, or --clear")
        if a.commit and a.commit not in {c["id"] for c in plan["commits"]}:
            die(f"no commit {a.commit} in the plan")
        save(d, "stop", {"commit": a.commit, "reason": a.reason, "head_sha": head()})


def cmd_packet(a):
    d = issue_dir(a.issue)
    with locked(d):
        work, plan = load(d, "work", required=True), load(d, "plan")
        if not tree_clean():
            die("the working tree is not clean")
        prog = progress(d)
        if plan:
            if load(d, "stop"):
                die("the implementation is stopped; run the implement skill first")
            if prog["errors"]:
                die("the commit trailers have problems; run sy progress to see them")
            if prog["next"]:
                die(f"the implementation is not done: {prog['next']} has no commit")
        titles = {c["id"]: c["title"] for c in plan["commits"]} if plan else {}
        pkt = {"issue": work["issue"], "checks": work["checks"],
               "range": {"base_sha": work["base_sha"], "head_sha": prog["head"]},
               "grill": strip(load(d, "grill")), "plan": strip(plan),
               "implementation": None if not plan else {
                   "commits": [{**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "reviewed_by")},
                                "title": titles[c["id"]]} for c in prog["commits"]],
                   "extra": prog["extra"]}}
        with open(os.path.join(d, "review-packet.json"), "w", encoding="utf-8") as f:
            json.dump(pkt, f, indent=2)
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

def changed_inputs(d, data):
    return [name for name, h in (data.get("inputs") or {}).items() if file_hash(d, name[:-5]) != h]


def stages(d, prog):
    g, plan, rv, stop = (load(d, k) for k in ("grill", "plan", "review", "stop"))
    out = [("grill", "Grill", "done" if g else "not_started", f"{len(g['decisions'])} decisions" if g else "")]
    out.append(("plan", "Plan", ("stale" if changed_inputs(d, plan) else "done") if plan else "not_started",
                f"{len(plan['commits'])} commits" + (", approved" if plan.get("approved") else "") if plan else ""))
    n_done, n = sum(1 for c in prog["commits"] if c["sha"]), len(prog["commits"])
    st = "stopped" if stop else "done" if n and n_done == n else "in_progress" if n_done else "not_started"
    out.append(("implement", "Implement", st, f"{n_done} of {n} committed" if n else ""))
    if rv:
        out.append(("review", "Review", "stale" if rv["range"]["head_sha"] != prog["head"] else "done",
                    rv["verdict"].replace("_", " ")))
    else:
        out.append(("review", "Review", "not_started", ""))
    return out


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
    a.fn(a)


if __name__ == "__main__":
    main()
