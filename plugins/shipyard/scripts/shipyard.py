#!/usr/bin/env python3
"""shipyard: stage files, report and GitHub helper for the shipyard plugin.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, fcntl, hashlib, html, json, os, re, subprocess, sys
from contextlib import contextmanager
from datetime import datetime, timezone

VERSION = "1.3.0"
CONFIG = ".shipyard.json"
FOLDER = ".shipyard"
SCHEMA = {k: f"shipyard/{k}@1" for k in ("work", "grill", "plan", "implementation", "review", "pr")}
SEV_ORDER = {"blocking": 0, "should": 1, "nit": 2}
VERDICTS = ("approve", "approve_with_comments", "changes_requested")

RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_URL = re.compile(r"^https://github\.com/[A-Za-z0-9_.\-/]+(#[A-Za-z0-9_-]+)?$")
RE_ID = {p: re.compile(rf"^{p}\d+$") for p in ("D", "AC", "C", "R")}
RE_CHECK = re.compile(r"^[\w-]+$")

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


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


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


def save(d, kind, data, event, skill, inputs=None):
    """Write a stage file atomically, log the event and render the report.
    inputs: the stage kinds it was made from, hashed now, or a dict of hashes taken earlier."""
    data = {"schema": SCHEMA[kind], **{k: v for k, v in data.items() if k != "schema"}}
    if inputs is not None:
        data["inputs"] = inputs if isinstance(inputs, dict) else input_hashes(d, inputs)
    tmp = os.path.join(d, f"{kind}.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, os.path.join(d, f"{kind}.json"))
    log(d, skill, event)


def log(d, skill, event):
    with open(os.path.join(d, "events.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": now(), "skill": skill, "event": event}) + "\n")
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
                         "base": base, "base_sha": base_sha, "branch": branch, "checks": list(checks.values()),
                         "report_url": None},
             f"Set up branch {branch} from {base} @ {base_sha[:7]}", "setup", inputs=[])
    print(os.path.join(d, "work.json"))


def cmd_put(a):
    d = issue_dir(a.issue)
    data = read_json(a.file)
    with locked(d):
        load(d, "work", required=True)
        if a.kind == "grill":
            validate_grill(data)
            keep = {k: data[k] for k in TEMPLATES["grill"]}
            save(d, "grill", keep, f"Grill captured: {len(data['decisions'])} decisions, {len(data['acceptance'])} criteria",
                 "plan", inputs=[])
        elif a.kind == "plan":
            g = load(d, "grill", required=True)
            validate_plan(data, g)
            if a.approved_rounds is not None and a.approved_rounds < 1:
                die("--approved-rounds counts each time the user saw the plan, so it is 1 or more")
            approval = {"by": "user", "rounds": a.approved_rounds} if a.approved_rounds is not None else None
            save(d, "plan", {"commits": data["commits"], "approval": approval},
                 f"Plan: {len(data['commits'])} commits" + (f", approved after {a.approved_rounds} rounds" if approval else ""),
                 "plan", inputs=["grill"])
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
            save(d, "review", {"range": pkt["range"], **keep}, f"Review: {data['verdict']}, {len(data['findings'])} findings",
                 "review", inputs=pkt["inputs"])
    print(os.path.join(d, f"{a.kind}.json"))


def impl_cmd(fn):
    def wrapper(a):
        d = issue_dir(a.issue)
        with locked(d):
            im = load(d, "implementation", required=True)
            if im["state"] != "in_progress":
                die(f"implementation is {im['state']}")
            event = fn(a, d, im)
            save(d, "implementation", im, event, "implement")
    return wrapper


def cmd_begin(a):
    d = issue_dir(a.issue)
    with locked(d):
        load(d, "work", required=True)
        plan = load(d, "plan", required=True)
        im = load(d, "implementation")
        if im and im["state"] == "in_progress" and not a.force:
            die("an implementation is in progress; use --force to start again")
        commits = [{"id": c["id"], "state": "planned", "sha": None, "checks": {}, "tdd": None,
                    "user_review": None, "deviations": []} for c in plan["commits"]]
        save(d, "implementation", {"mode": a.mode, "state": "in_progress", "head_sha": None, "final_checks": {},
                                   "stop": None, "commits": commits},
             f"Implementation started ({a.mode})", "implement", inputs=["plan"])


def find(im, cid):
    for c in im["commits"]:
        if c["id"] == cid:
            return c
    die(f"no commit {cid} in the plan")


@impl_cmd
def cmd_start(a, d, im):
    nxt = next((c for c in im["commits"] if c["state"] != "done"), None)
    if not nxt or nxt["id"] != a.commit:
        die(f"the next commit is {nxt['id'] if nxt else 'none'}, not {a.commit}")
    nxt["state"] = "in_progress"
    return f"{a.commit} started"


@impl_cmd
def cmd_done(a, d, im):
    c = find(im, a.commit)
    if c["state"] != "in_progress":
        die(f"{a.commit} is not in progress")
    if not (a.tdd == "red-seen" or (a.tdd.startswith("n/a:") and len(a.tdd) > 5)):
        die("--tdd must be red-seen or 'n/a: <reason>'")
    if im["mode"] == "user-review" and not a.user_outcome:
        die("user-review mode needs --user-rounds and --user-outcome")
    if not tree_clean():
        die("the working tree is not clean; commit all files of this commit first")
    sha = head()
    work = load(d, "work")
    if sha == work["base_sha"] or sha in {x["sha"] for x in im["commits"]}:
        die("HEAD is not a new commit")
    if f"Plan: {a.commit}" not in run(["git", "log", "-1", "--format=%B"]).splitlines():
        die(f"the HEAD commit message has no 'Plan: {a.commit}' line")
    c.update(state="done", sha=sha, tdd=a.tdd,
             checks={k["name"]: "pass" for k in work["checks"] if k["when"] == "commit"})
    if a.user_outcome:
        c["user_review"] = {"rounds": a.user_rounds or 1, "outcome": a.user_outcome}
    im["head_sha"] = sha
    return f"{a.commit} committed {sha[:7]}"


@impl_cmd
def cmd_deviate(a, d, im):
    find(im, a.commit)["deviations"].append({"what": a.what, "why": a.why, "impact": a.impact, "source": a.source})
    return f"{a.commit} deviation ({a.impact}, {a.source})"


@impl_cmd
def cmd_stop(a, d, im):
    if a.commit:
        find(im, a.commit)["state"] = "failed"
    im["state"] = "stopped"
    im["stop"] = {"commit": a.commit, "reason": a.reason}
    return f"Stopped: {a.reason}"


@impl_cmd
def cmd_finish(a, d, im):
    left = [c["id"] for c in im["commits"] if c["state"] != "done"]
    if left:
        die(f"commits not done: {', '.join(left)}")
    if not tree_clean():
        die("the working tree is not clean")
    im["final_checks"] = {k["name"]: "pass" for k in load(d, "work")["checks"] if k["when"] == "final"}
    im["state"] = "complete"
    im["head_sha"] = head()
    return "Implementation complete"


def cmd_packet(a):
    d = issue_dir(a.issue)
    with locked(d):
        work = load(d, "work", required=True)
        im = load(d, "implementation")
        if im and im["state"] != "complete":
            die(f"implementation is {im['state']}; finish it first")
        if not tree_clean():
            die("the working tree is not clean")
        plan = load(d, "plan")
        titles = {c["id"]: c for c in plan["commits"]} if plan else {}
        pkt = {"issue": work["issue"], "checks": work["checks"],
               "range": {"base_sha": work["base_sha"], "head_sha": head()},
               "grill": strip(load(d, "grill")), "plan": strip(plan),
               "implementation": None if not im else {"mode": im["mode"], "commits": [
                   {**{k: c[k] for k in ("id", "sha", "tdd", "deviations", "user_review")},
                    "title": titles.get(c["id"], {}).get("title")} for c in im["commits"]]},
               "inputs": input_hashes(d, ("grill", "plan", "implementation"))}
        with open(os.path.join(d, "review-packet.json"), "w", encoding="utf-8") as f:
            json.dump(pkt, f, indent=2)
        log(d, "review", f"Review packet for {work['base_sha'][:7]}..{pkt['range']['head_sha'][:7]}")
    print(os.path.join(d, "review-packet.json"))


def strip(x):
    return None if x is None else {k: v for k, v in x.items() if k not in ("schema", "inputs")}


def cmd_draft(a):
    d = issue_dir(a.issue)
    with locked(d):
        work = load(d, "work", required=True)
        rv, im = load(d, "review"), load(d, "implementation")
        if not tree_clean():
            die("the working tree is not clean")
        h = head()
        if im and im["state"] != "complete":
            die(f"implementation is {im['state']}")
        if rv and rv["range"]["head_sha"] != h:
            die("HEAD moved after the review, so no PR was made; ask the user whether to review again or to draft without a review")
        body = pr_body(d, a.summary) if not a.body else open(a.body, encoding="utf-8").read()
        body = md_safe(body)
        n = work["issue"]["number"]
        if f"Closes #{n}" not in body:
            body = f"Closes #{n}\n\n{body}"
        bp = os.path.join(d, "pr.md")
        with open(bp, "w", encoding="utf-8") as f:
            f.write(body)
        run(["git", "push", "-u", "origin", f"HEAD:refs/heads/{work['branch']}"])
        found = json.loads(run(["gh", "pr", "list", "--head", work["branch"], "--state", "open", "--json", "number,url"]) or "[]")
        if found:
            url = found[0]["url"]
            run(["gh", "pr", "edit", str(found[0]["number"]), "--body-file", bp])
        else:
            out = run(["gh", "pr", "create", "--draft", "--base", work["base"], "--head", work["branch"],
                       "--title", work["issue"]["title"], "--body-file", bp])
            url = next((x for x in out.splitlines() if "/pull/" in x), "").strip()
        m = re.search(r"/pull/(\d+)$", url or "")
        if not safe_url(url) or not m:
            die(f"cannot read the PR URL from gh: {url!r}")
        save(d, "pr", {"number": int(m.group(1)), "url": url, "draft": True, "head_sha": h, "summary": a.summary,
                       "reviewed": rv is not None, "body_file": "pr.md"},
             f"Draft PR #{m.group(1)}", "draft-pr", inputs=["review", "implementation"])
    print(url)


def cmd_report_url(a):
    d = issue_dir(a.issue)
    if not a.url.startswith("https://"):
        die("the report URL must use https")
    with locked(d):
        w = load(d, "work", required=True)
        w["report_url"] = a.url
        save(d, "work", w, "Report link recorded", "setup")


def cmd_drop_review(a):
    d = issue_dir(a.issue)
    with locked(d):
        p = os.path.join(d, "review.json")
        if not os.path.exists(p):
            die("there is no review.json to drop")
        os.remove(p)
        log(d, "draft-pr", "Review dropped: the user chose to draft without a review")


def cmd_status(a):
    d = issue_dir(a.issue)
    files = {"grill": "grill", "plan": "plan", "implement": "implementation", "review": "review", "pr": "pr"}
    out = {}
    for k, _, st, det in stages(d):
        out[k] = {"state": st, "detail": det}
        data = load(d, files[k])
        if st == "stale" and (changed := changed_inputs(d, data)):
            out[k]["changed"] = changed
        if st == "stopped":
            out[k]["reason"] = data["stop"]["reason"]
    print(json.dumps(out, indent=2))


def cmd_render(a):
    d = issue_dir(a.issue)
    load(d, "work", required=True)
    print(write_report(d))


def cmd_template(a):
    print(json.dumps(TEMPLATES[a.kind], indent=2))


# ---------- PR body ----------

def md_safe(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = t.replace("<", "&lt;").replace("![", "!\\[")
    return re.sub(r"@(?=[A-Za-z0-9])", "@​", t)


def pr_body(d, summary):
    work, g, plan, im, rv = (load(d, k) for k in ("work", "grill", "plan", "implementation", "review"))
    L = [f"Closes #{work['issue']['number']}", "", summary, ""]
    if g:
        L += ["## Decisions", ""] + [f"- **{x['id']}** {x['decision']}" for x in g["decisions"]] + [""]
    if im:
        titles = {c["id"]: c["title"] for c in plan["commits"]} if plan else {}
        L += ["## Commits", ""] + [f"- **{c['id']}** {titles.get(c['id'], '')} ({(c['sha'] or 'not committed')[:7]})"
                                   for c in im["commits"]] + [""]
        devs = [(c["id"], x) for c in im["commits"] for x in c["deviations"]]
        if devs:
            L += ["## Deviations from plan", ""] + [f"- **{i}** ({x['source']}) {x['what']} Why: {x['why']}" for i, x in devs] + [""]
    L += ["## Agent review", ""]
    if rv:
        n = {k: sum(1 for f in rv["findings"] if f["severity"] == k) for k in SEV_ORDER}
        L += [f"Verdict: **{rv['verdict'].replace('_', ' ')}**. {n['blocking']} blocking, {n['should']} should fix, "
              f"{n['nit']} nit{'' if n['nit'] == 1 else 's'}.", "", rv["summary"], ""]
        L += [f"- [ ] **{f['id']}** ({f['severity']}) {f['finding']} `{f.get('file') or ''}`"
              for f in sorted(rv["findings"], key=lambda f: SEV_ORDER[f["severity"]]) if f["severity"] != "nit"]
    else:
        L.append("Not reviewed.")
    return "\n".join(L) + "\n"


# ---------- report ----------

STAGES = [("grill", "Grill"), ("plan", "Plan"), ("implement", "Implement"), ("review", "Review"), ("pr", "Draft PR")]


def changed_inputs(d, data):
    return [name for name, h in (data.get("inputs") or {}).items() if file_hash(d, name[:-5]) != h]


def stale(d, data):
    return bool(changed_inputs(d, data))


def stages(d):
    g, plan, im, rv, pr = (load(d, k) for k in ("grill", "plan", "implementation", "review", "pr"))
    out = []
    out.append(("grill", "Grill", "done" if g else "not_started",
                f"{len(g['decisions'])} decisions" if g else ""))
    out.append(("plan", "Plan", ("stale" if stale(d, plan) else "done") if plan else "not_started",
                f"{len(plan['commits'])} commits" + (", approved" if plan.get("approval") else "") if plan else ""))
    if im:
        n_done = sum(1 for c in im["commits"] if c["state"] == "done")
        st = {"in_progress": "in_progress", "complete": "done", "stopped": "stopped"}[im["state"]]
        out.append(("implement", "Implement", "stale" if stale(d, im) else st,
                    f"{n_done} of {len(im['commits'])} committed · {im['mode']}"))
    else:
        out.append(("implement", "Implement", "not_started", ""))
    if rv:
        moved = im is not None and im.get("head_sha") and im["head_sha"] != rv["range"]["head_sha"]
        out.append(("review", "Review", "stale" if moved or stale(d, rv) else "done", rv["verdict"].replace("_", " ")))
    else:
        out.append(("review", "Review", "not_started", ""))
    out.append(("pr", "Draft PR", ("stale" if stale(d, pr) else "done") if pr else "not_started",
                f"#{pr['number']}" + ("" if pr["reviewed"] else " · not reviewed") if pr else ""))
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
COMMIT_PILL = {"planned": ("Planned", "s-blocked"), "in_progress": ("In progress", "s-progress"),
               "done": ("Done", "s-ready"), "failed": ("Failed", "s-cyc")}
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


def render(d):
    work = load(d, "work", required=True)
    g, plan, im, rv, pr = (load(d, k) for k in ("grill", "plan", "implementation", "review", "pr"))
    events = []
    p = os.path.join(d, "events.jsonl")
    if os.path.exists(p):
        events = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    st = stages(d)
    iss, repo = work["issue"], work["issue"]["repo"]
    plan_c = {c["id"]: c for c in plan["commits"]} if plan else {}
    findings = sorted(rv["findings"], key=lambda f: (SEV_ORDER[f["severity"]], f["id"])) if rv else []
    sev_n = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    cov = {c["ac"]: c for c in rv["coverage"]} if rv else {}
    ac = g["acceptance"] if g else []
    done_n = sum(1 for c in im["commits"] if c["state"] == "done") if im else 0
    n_c = len(im["commits"]) if im else len(plan_c)
    devs = [(c["id"], x) for c in im["commits"] for x in c["deviations"]] if im else []

    o = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>#{e(iss['number'])} {e(iss['title'])}</title><style>{CSS}</style></head><body><main>",
         f'<div class="meta">Shipyard · {e(repo)}</div>',
         f'<h1>{link(iss.get("url"), "#" + str(iss["number"]))} {e(iss["title"])}</h1>',
         f'<div class="meta">{e(events[-1]["at"] if events else "")} · branch <code>{e(work["branch"])}</code> from '
         f'<code>{e(work["base"])}</code> @ {e(work["base_sha"][:7])}'
         + (f' · {link(pr["url"], "draft PR #" + str(pr["number"]))}' if pr else "") + "</div>"]
    if im and im["state"] == "stopped":
        o.append(f'<div class="card alert"><b>Stopped.</b> {e(im["stop"]["reason"])}</div>')
    if pr and pr.get("summary"):
        o.append(f'<div class="card">{e(pr["summary"])}</div>')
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
    if pr and not pr["reviewed"]:
        attn.append(f"{pill('Not reviewed', 's-cross')} The draft PR has no agent review.")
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
        if plan.get("approval"):
            o.append(f"<p class='mute'>Plan approved by the user after {e(plan['approval']['rounds'])} round(s).</p>")
        imc = {c["id"]: c for c in im["commits"]} if im else {}
        rows = []
        for cid, pc in plan_c.items():
            c = imc.get(cid, {"state": "planned"})
            dvs = c.get("deviations", [])
            hr = c.get("user_review")
            tdd = c.get("tdd")
            rows.append([
                f"<span class='sid'>{e(cid)}</span>",
                f"<b>{e(pc['title'])}</b><div class='mute' style='font-size:13px'>{e(pc['why'])}</div>"
                + (f"<div class='mono mute'>{e(', '.join(pc['files']))}</div>" if pc["files"] else "")
                + "".join(f"<div style='font-size:13px'>{pill('Deviated · ' + dv['source'], 's-cross')} {e(dv['what'])}</div>" for dv in dvs),
                pill(*COMMIT_PILL[c["state"]]),
                link(f"https://github.com/{repo}/commit/{c['sha']}", c["sha"][:7], "mono") if c.get("sha") else "—",
                ids(pc["decisions"]), ids(pc["acceptance"]),
                (pill("Red seen", "s-ready") if tdd == "red-seen" else f"<span class='mute'>{e(tdd)}</span>") if tdd
                else f"<span class='mute'>{e('planned' if pc['tdd'] == 'expected' else pc['tdd'])}</span>",
                f"{e(hr['outcome'].capitalize())} · {e(hr['rounds'])} round(s)" if hr else "—"])
        o.append(table(["ID", "Commit", "State", "SHA", "Decisions", "Criteria", "TDD", "User review"], rows))
        if devs:
            o.append("<h2>Deviations</h2>" + table(["Commit", "What changed", "Why", "Impact", "Source"], [
                [f"<span class='sid'>{e(i)}</span>", e(x["what"]), f"<span class='mute'>{e(x['why'])}</span>",
                 pill("Flag", "s-cross") if x["impact"] == "flag" else pill("Minor", "s-blocked"), e(x["source"])]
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
    o.append("<h2>Timeline</h2><details><summary>Show</summary>" + table(["Time", "Skill", "Event"], [
        [f"<span class='mono mute'>{e(x['at'])}</span>", e(x["skill"]), e(x["event"])] for x in events]) + "</details>")
    o.append(f"<footer>Shipyard {VERSION}. The review is by a separate agent that saw the plan and the diff, not the "
             "implementer's reasoning. Blocking: fix before merge. Should fix: expected. Nit: optional.</footer></main></body></html>")
    return "\n".join(o)


def write_report(d):
    p = os.path.join(d, "report.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(render(d))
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
    p.add_argument("--approved-rounds", type=int, help="plan only: rounds of user approval")
    p = sub("begin", cmd_begin, "start the implementation of the plan")
    p.add_argument("--mode", choices=["autonomous", "user-review"], default="autonomous")
    p.add_argument("--force", action="store_true")
    sub("start", cmd_start, "mark the next commit in progress").add_argument("commit")
    p = sub("done", cmd_done, "record HEAD as the commit")
    p.add_argument("commit")
    p.add_argument("--tdd", required=True, help="red-seen or 'n/a: <reason>'")
    p.add_argument("--user-rounds", type=int)
    p.add_argument("--user-outcome", choices=["approved", "edited"])
    p = sub("deviate", cmd_deviate, "record a deviation from the plan")
    p.add_argument("commit")
    p.add_argument("--what", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--impact", choices=["minor", "flag"], required=True)
    p.add_argument("--source", choices=["agent", "user"], default="agent")
    p = sub("stop", cmd_stop, "stop the implementation")
    p.add_argument("--reason", required=True)
    p.add_argument("--commit")
    sub("finish", cmd_finish, "mark the implementation complete after the final checks pass")
    sub("packet", cmd_packet, "write review-packet.json for the reviewer")
    p = sub("draft", cmd_draft, "push and open or update the draft PR")
    p.add_argument("--summary", required=True)
    p.add_argument("--body", help="PR body file, for a repo PR template")
    sub("drop-review", cmd_drop_review, "delete review.json, to draft without a review")
    sub("report-url", cmd_report_url, "record the published report link").add_argument("url")
    sub("status", cmd_status, "print the state of each stage as JSON")
    sub("render", cmd_render, "render report.html again")
    sub("template", cmd_template, "print the JSON format for a file", issue=False).add_argument(
        "kind", choices=list(TEMPLATES))
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
