"""Setup and the commands for every stage: init, status, render and template."""
import json, os, pathlib

from .. import ShipyardError, git, report, store
from ..schemas import CONFIG, RE_REPO, TEMPLATES, parse_checks, safe_url, slug
from ..store import changed_inputs, issue_dir, load, locked


def cmd_init(a):
    root, d = git.repo_root(), issue_dir(a.issue)
    if os.path.exists(os.path.join(d, "work.json")) and not a.force:
        print(os.path.join(d, "work.json"))
        return
    git.gh_auth()
    if not git.tree_clean():
        raise ShipyardError("the working tree is not clean; commit or stash first")
    iss = git.gh_issue(a.issue)
    repo, base = git.gh_repo()
    if not RE_REPO.match(repo):
        raise ShipyardError(f"unexpected repo name {repo!r}")
    checks = {c["name"]: c for c in store.config_checks(root) + parse_checks(a.check, "commit") + parse_checks(a.final_check, "final")}
    if not any(c["when"] == "commit" for c in checks.values()):
        raise ShipyardError(f"give one or more --check NAME=COMMAND, or add checks to {CONFIG}")
    branch = git.branch()
    if branch == base:
        branch = f"{a.issue}-{slug(iss['title'])}"
        git.switch_new(branch)
    git.fetch(base)
    git.fork_point(base, iss["number"])  # stop before work.json exists when there is none
    store.exclude_folder()
    with locked(d):
        store.save(d, "work", {"issue": {"number": iss["number"], "title": iss["title"], "url": safe_url(iss["url"]),
                                         "repo": repo},
                               "base": base, "branch": branch, "checks": list(checks.values())})
        report.write(d)
    print(os.path.join(d, "work.json"))


def cmd_status(a):
    d = issue_dir(a.issue)
    planned_commits, stop = load(d, "plan-commits"), load(d, "stop")
    out = {k: {"state": st, **({} if approved is None else {"approved": approved})}
           for k, _, st, _, approved in store.stages(d, store.progress(d))}
    if out["plan-commits"]["state"] == "stale":
        out["plan-commits"]["changed"] = changed_inputs(d, planned_commits)
    if stop:
        out["implement"]["reason"] = stop["reason"]
    print(json.dumps(out, indent=2))


def cmd_render(a):
    d = issue_dir(a.issue)
    load(d, "work", required=True)
    print(pathlib.Path(report.write(d)).resolve().as_uri())


def cmd_template(a):
    print(json.dumps(TEMPLATES[a.kind], indent=2))


def register(sub):
    p = sub("init", cmd_init, "set up the issue folder and branch (does nothing if work.json exists)")
    p.add_argument("--check", action="append", metavar="NAME=COMMAND")
    p.add_argument("--final-check", action="append", metavar="NAME=COMMAND")
    p.add_argument("--force", action="store_true")
    sub("status", cmd_status, "print the state of each stage as JSON")
    sub("render", cmd_render, "render report.html again and print its file:// URL")
    sub("template", cmd_template, "print the JSON format for a file", issue=False).add_argument(
        "kind", choices=list(TEMPLATES))
