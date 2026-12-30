"""File input/output for the issue folder .shipyard/<n>/: stage files, the lock and the repo config."""
import fcntl, json, os
from contextlib import contextmanager

from . import VERSION, ShipyardError, git, status
from . import schemas
from .schemas import CONFIG, SCHEMA, validate_config

FOLDER = ".shipyard"
ARCHIVED = ("implement", "review", "answers")  # the stage files that a start over archives
STORED = {"work": schemas.Work, "plan-commits": schemas.PlanCommits,
          "implement": schemas.Implement, "review": schemas.Review, "stop": schemas.Stop,
          "answers": schemas.Answers, "approval": schemas.Approval, "final-checks": schemas.FinalChecks}


def issue_dir(n):
    return os.path.join(git.repo_root(), FOLDER, str(n))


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
        raise ShipyardError(f"cannot read {path}: {ex}")


def write_json(path, data):
    """Write atomically: a reader never sees half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load(d, kind, required=False):
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        if required:
            raise ShipyardError(f"{kind}.json does not exist; run the earlier stage first")
        return None
    data = read_json(p)
    if not isinstance(data, dict):
        raise ShipyardError(f"{kind}.json must be an object")
    if data.get("schema") != SCHEMA[kind]:
        raise ShipyardError(f"{kind}.json has schema {data.get('schema')!r}; this version (shipyard {VERSION}) reads {SCHEMA[kind]}")
    if kind == "work" and "base_sha" in data:  # sy stored the fork point there before 1.8.0
        raise ShipyardError(f"work.json is from an older version of shipyard; run sy init --issue {os.path.basename(d)} "
                            f"--force with a --check or --final-check option for each check in it")
    return schemas.load(STORED[kind], data, f"{kind}.json")


def save(d, kind, data):
    """Write a stage file with its schema."""
    data = {"schema": SCHEMA[kind], **{k: v for k, v in data.items() if k != "schema"}}
    write_json(os.path.join(d, f"{kind}.json"), data)


def remove(d, kind):
    """Delete a stage file, or a draft ("<stage>.draft"). Returns whether it existed."""
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        return False
    os.remove(p)
    return True


def start_overs(d):
    """How many times the issue was started over: the highest number of its archives."""
    k = 0
    while any(os.path.exists(os.path.join(d, f"{kind}-{k + 1}.json")) for kind in ARCHIVED):
        k += 1
    return k


def archive_names(d):
    """The archive name that a start over gives each stage file: <kind>-1.json, <kind>-2.json, ... Files archived
    together share a number. It always has one for implement, so that start_overs counts each start over."""
    k = start_overs(d) + 1
    return {kind: f"{kind}-{k}.json" for kind in ARCHIVED
            if kind == "implement" or os.path.exists(os.path.join(d, f"{kind}.json"))}


def config_checks(root):
    p = os.path.join(root, CONFIG)
    return validate_config(read_json(p)) if os.path.exists(p) else []


def exclude_folder():
    """Keep .shipyard/ out of git through .git/info/exclude."""
    excl = os.path.abspath(git.git_path("info/exclude"))
    os.makedirs(os.path.dirname(excl), exist_ok=True)
    lines = open(excl, encoding="utf-8").read().splitlines() if os.path.exists(excl) else []
    if f"{FOLDER}/" not in lines:
        with open(excl, "a", encoding="utf-8") as f:
            f.write(f"\n{FOLDER}/\n")


def final_checks(work):
    return {c["name"] for c in work["checks"] if c["when"] == "final"}


def entries(d):
    return (load(d, "implement") or {"entries": []})["entries"]


def answers(d):
    return (load(d, "answers") or {"answers": []})["answers"]


def progress(d):
    """`sy progress` for the issue: its fork point from the base, its commits matched to its entries and planned
    commits, and whether the final checks passed on HEAD."""
    work, plan_commits, review = load(d, "work", required=True), load(d, "plan-commits"), load(d, "review")
    planned_commits = plan_commits["commits"] if plan_commits else []
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    prog = status.match_entries(issue, planned_commits, entries(d),
                                git.commits(base_sha) if planned_commits else [], git.head(),
                                review["rounds"][-1]["range"]["head_sha"] if review else None)
    passed = load(d, "final-checks")
    return {"base_sha": base_sha, **prog,
            "final_checks_passed": passed is not None and passed["head_sha"] == prog["head"]}


def stages(d, prog):
    """The state of each stage of the issue."""
    plan_commits, rv, stop = (load(d, k) for k in ("plan-commits", "review", "stop"))
    return status.stages(plan_commits, rv, stop, prog)
