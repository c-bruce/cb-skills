"""File input/output for the issue folder .shipyard/<n>/: stage files, hashes, the lock and the repo config."""
import fcntl, hashlib, json, os
from contextlib import contextmanager

from . import VERSION, ShipyardError, git, status
from . import schemas
from .schemas import CONFIG, SCHEMA, validate_config

FOLDER = ".shipyard"
STORED = {"work": schemas.Work, "grill": schemas.Grill, "plan-commits": schemas.PlanCommits,
          "implement": schemas.Implement, "review": schemas.Review, "stop": schemas.Stop}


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


def save(d, kind, data, inputs=None):
    """Write a stage file with its schema. inputs: the stage kinds it was made from, stored as hashes."""
    data = {"schema": SCHEMA[kind], **{k: v for k, v in data.items() if k != "schema"}}
    if inputs is not None:
        data["inputs"] = input_hashes(d, inputs)
    write_json(os.path.join(d, f"{kind}.json"), data)


def remove(d, kind):
    """Delete a stage file. Returns whether it existed."""
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        return False
    os.remove(p)
    return True


def archive_names(d, kinds):
    """The archive name of each stage file in kinds that exists: <kind>-1.json, <kind>-2.json, ... They share the
    first number that is free for every kind, so files archived together stay together."""
    k = 1
    while any(os.path.exists(os.path.join(d, f"{kind}-{k}.json")) for kind in kinds):
        k += 1
    return {kind: f"{kind}-{k}.json" for kind in kinds if os.path.exists(os.path.join(d, f"{kind}.json"))}


def content_hash(d, kind):
    """The hash of a stage file without its approval, so that approving a file does not change the hash."""
    p = os.path.join(d, f"{kind}.json")
    if not os.path.exists(p):
        return None
    content = {k: v for k, v in read_json(p).items() if k != "approved"}
    return "sha256:" + hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def input_hashes(d, kinds):
    return {f"{k}.json": h for k in kinds if (h := content_hash(d, k))}


def changed_inputs(d, data):
    """The input files that changed after data was saved."""
    return [name for name, h in (data.get("inputs") or {}).items() if content_hash(d, name[:-5]) != h]


def refuse_stale_planned_commits(d, planned_commits):
    if changed_inputs(d, planned_commits):
        raise ShipyardError("plan-commits.json is stale: grill.json changed after it was made. "
                            "Plan the commits again first")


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


def progress(d):
    """`sy progress` for the issue: its fork point from the base, and its commits matched to its entries and planned commits."""
    work, planned_commits, review = load(d, "work", required=True), load(d, "plan-commits"), load(d, "review")
    issue = work["issue"]["number"]
    base_sha = git.fork_point(work["base"], issue)
    prog = status.match_entries(issue, planned_commits, entries(d), git.commits(base_sha) if planned_commits else [],
                                git.head(), review["rounds"][-1]["range"]["head_sha"] if review else None)
    return {"base_sha": base_sha, **prog}


def stages(d, prog):
    """The state of each stage of the issue."""
    g, planned_commits, rv, stop = (load(d, k) for k in ("grill", "plan-commits", "review", "stop"))
    planned_stale = bool(planned_commits and changed_inputs(d, planned_commits))
    return status.stages(g, planned_commits, planned_stale, rv, stop, prog)
