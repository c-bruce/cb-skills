"""Setup and the commands for every stage: init, status, render and template."""
import json, os, pathlib

from .. import ShipyardError, git, report, store
from ..schemas import CONFIG, RE_REPO, TEMPLATES, parse_checks, safe_url, slug
from ..store import find_issue_dir, load, locked


def cmd_init(args):
    root, issue_dir = git.repo_root(), find_issue_dir(args.issue)
    if os.path.exists(os.path.join(issue_dir, "work.json")) and not args.force:
        print(os.path.join(issue_dir, "work.json"))
        return
    git.gh_auth()
    store.exclude_folder()  # first: an older version can have left an untracked .shipyard/
    if not git.tree_clean():
        raise ShipyardError("the working tree is not clean; commit or stash first")
    issue = git.gh_issue(args.issue)
    repo, base = git.gh_repo()
    if not RE_REPO.match(repo):
        raise ShipyardError(f"unexpected repo name {repo!r}")
    given = parse_checks(args.check, "commit") + parse_checks(args.final_check, "final")
    checks = {c["name"]: c for c in store.config_checks(root) + given}
    if not any(c["when"] == "commit" for c in checks.values()):
        raise ShipyardError(f"give one or more --check NAME=COMMAND, or add checks to {CONFIG}")
    branch = git.branch()
    if branch == base:
        branch = f"{args.issue}-{slug(issue['title'])}"
        git.switch_new(branch)
    git.fetch(base)
    git.fork_point(base, issue["number"])  # stop before work.json exists when there is none
    os.makedirs(issue_dir, exist_ok=True)
    with locked(issue_dir):
        store.save(issue_dir, "work", {"issue": {"number": issue["number"], "title": issue["title"],
                                                 "url": safe_url(issue["url"]), "repo": repo},
                                       "base": base, "branch": branch, "checks": list(checks.values())})
        report.write(issue_dir)
    print(os.path.join(issue_dir, "work.json"))


def cmd_status(args):
    issue_dir = find_issue_dir(args.issue)
    stop = load(issue_dir, "stop")
    out = {k: {"state": st} for k, _, st, _ in store.stages(issue_dir, store.progress(issue_dir))}
    if stop:
        out["implement"]["reason"] = stop["reason"]
    print(json.dumps(out, indent=2))


def cmd_render(args):
    issue_dir = find_issue_dir(args.issue)
    load(issue_dir, "work", required=True)
    print(pathlib.Path(report.write(issue_dir)).resolve().as_uri())


def cmd_template(args):
    print(json.dumps(TEMPLATES[args.kind], indent=2))


def register(add_command, begin, input_):
    command = add_command("init", cmd_init, "set up the issue folder and branch (does nothing if work.json exists)")
    command.add_argument("--check", action="append", metavar="NAME=COMMAND")
    command.add_argument("--final-check", action="append", metavar="NAME=COMMAND")
    command.add_argument("--force", action="store_true")
    add_command("status", cmd_status, "print the state of each stage as JSON")
    add_command("render", cmd_render, "render report.html again and print its file:// URL")
    add_command("template", cmd_template, "print the JSON format for a file", issue=False).add_argument(
        "kind", choices=list(TEMPLATES))
