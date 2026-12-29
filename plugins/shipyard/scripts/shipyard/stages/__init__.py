"""The stages. Each module registers its own subcommands with register(sub, put, begin), the kinds of stage file that
it stores through `sy put` in its PUT dict, and the stage that it checks for `sy begin` in its BEGIN dict. put is the
parser of `sy put`, and begin has the parser of `sy begin` for each stage: a module adds its own options to them."""
import json, os

from .. import End, report
from ..store import issue_dir, load, locked, read_json
from . import implement, plan_commits, review, setup

MODULES = (setup, plan_commits, implement, review)
PUT = {kind: fn for m in MODULES for kind, fn in getattr(m, "PUT", {}).items()}
BEGIN = {stage: fn for m in MODULES for stage, fn in getattr(m, "BEGIN", {}).items()}


def cmd_put(a):
    """sy put <kind> <file>: validate a draft and store it as a stage file."""
    d = issue_dir(a.issue)
    data = read_json(a.file)
    with locked(d):
        load(d, "work", required=True)
        PUT[a.kind](a, d, data)
        report.write(d)
    print(os.path.join(d, f"{a.kind}.json"))


def cmd_begin(a):
    """sy begin <stage>: print whether the stage can start. Takes no lock, because locked() makes the issue folder."""
    try:
        out = {"end": None, **BEGIN[a.stage](a, issue_dir(a.issue))}
    except End as ex:
        out = {"end": str(ex), "choices": []}
    print(json.dumps(out, indent=2))
