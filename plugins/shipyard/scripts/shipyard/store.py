"""File input/output for the issue folder .shipyard/<n>/: stage files, the lock and the repo config."""
import fcntl, json, os
from contextlib import contextmanager

from . import VERSION, ShipyardError, git, status
from . import schemas
from .schemas import CONFIG, SCHEMA, validate_config

FOLDER = ".shipyard"
STORED = {"work": schemas.Work, "plan-commits": schemas.PlanCommits,
          "implement": schemas.Implement, "review": schemas.Review, "stop": schemas.Stop,
          "answers": schemas.Answers}


def find_issue_dir(issue):
    return os.path.join(git.repo_root(), FOLDER, str(issue))


def not_set_up(issue_dir):
    return ShipyardError(f"work.json does not exist; run sy init --issue {os.path.basename(issue_dir)} first")


@contextmanager
def locked(issue_dir):
    """Hold the lock of the issue folder. Only sy init makes the folder, so a command that fails before setup leaves
    no files."""
    try:
        lock_file = open(os.path.join(issue_dir, ".lock"), "w")
    except FileNotFoundError:
        raise not_set_up(issue_dir)
    with lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as ex:
        raise ShipyardError(f"cannot read {path}: {ex}")


def write_json(path, data):
    """Write atomically: a reader never sees half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load(issue_dir, kind, required=False):
    path = os.path.join(issue_dir, f"{kind}.json")
    if not os.path.exists(path):
        if not required:
            return None
        if kind == "work":
            raise not_set_up(issue_dir)
        raise ShipyardError(f"{kind}.json does not exist; run the earlier stage first")
    data = read_json(path)
    if not isinstance(data, dict):
        raise ShipyardError(f"{kind}.json must be an object")
    if data.get("schema") != SCHEMA[kind]:
        raise ShipyardError(f"{kind}.json has schema {data.get('schema')!r}; this version (shipyard {VERSION}) reads {SCHEMA[kind]}")
    if kind == "work" and "base_sha" in data:  # sy stored the fork point there before 1.8.0
        raise ShipyardError(f"work.json is from an older version of shipyard; run sy init "
                            f"--issue {os.path.basename(issue_dir)} --force with a --check or --final-check option "
                            f"for each check in it")
    return schemas.load(STORED[kind], data, f"{kind}.json")


def save(issue_dir, kind, data):
    """Write a stage file with its schema."""
    data = {"schema": SCHEMA[kind], **{k: v for k, v in data.items() if k != "schema"}}
    write_json(os.path.join(issue_dir, f"{kind}.json"), data)


def remove(issue_dir, kind):
    """Delete a stage file, or a draft ("<stage>.draft"), if it exists."""
    path = os.path.join(issue_dir, f"{kind}.json")
    if os.path.exists(path):
        os.remove(path)


def archive_names(issue_dir, kinds):
    """The archive name of each stage file in kinds that exists: <kind>-1.json, <kind>-2.json, ... They share the
    first number that is free for every kind, so files archived together stay together."""
    number = 1
    while any(os.path.exists(os.path.join(issue_dir, f"{kind}-{number}.json")) for kind in kinds):
        number += 1
    return {kind: f"{kind}-{number}.json" for kind in kinds if os.path.exists(os.path.join(issue_dir, f"{kind}.json"))}


def config_checks(root):
    path = os.path.join(root, CONFIG)
    return validate_config(read_json(path)) if os.path.exists(path) else []


def exclude_folder():
    """Keep .shipyard/ out of git through .git/info/exclude."""
    exclude_path = os.path.abspath(git.git_path("info/exclude"))
    os.makedirs(os.path.dirname(exclude_path), exist_ok=True)
    lines = open(exclude_path, encoding="utf-8").read().splitlines() if os.path.exists(exclude_path) else []
    if f"{FOLDER}/" not in lines:
        with open(exclude_path, "a", encoding="utf-8") as f:
            f.write(f"\n{FOLDER}/\n")


def final_checks(work):
    return {c["name"] for c in work["checks"] if c["when"] == "final"}


def entries(issue_dir):
    return (load(issue_dir, "implement") or {"entries": []})["entries"]


def answers(issue_dir):
    return (load(issue_dir, "answers") or {"answers": []})["answers"]


def progress(issue_dir):
    """`sy progress` for the issue: its fork point from the base, and its commits matched to its entries and planned commits."""
    work = load(issue_dir, "work", required=True)
    plan_commits, review = load(issue_dir, "plan-commits"), load(issue_dir, "review")
    planned_commits = plan_commits["commits"] if plan_commits else []
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    progress = status.match_entries(issue, planned_commits, entries(issue_dir),
                                    git.commits(base_sha) if planned_commits else [], git.head(),
                                    review["rounds"][-1]["range"]["head_sha"] if review else None)
    return {"base_sha": base_sha, **progress}


def stages(issue_dir, progress):
    """The state of each stage of the issue."""
    plan_commits, review, stop = (load(issue_dir, k) for k in ("plan-commits", "review", "stop"))
    return status.stages(plan_commits, review, stop, progress)
