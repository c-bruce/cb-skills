"""The stages. A module registers its own subcommands with register(sub), if it has any, and the kinds of
stage file that it stores through `sy put` in its PUT dict."""
import os

from .. import report, store
from ..store import issue_dir, load, locked, read_json
from . import grill, implement, plan_commits, review, setup

MODULES = (setup, grill, plan_commits, implement, review)
PUT = {kind: fn for m in MODULES for kind, fn in getattr(m, "PUT", {}).items()}
APPROVABLE = ("grill", "plan-commits")


def cmd_put(a):
    """sy put <kind> <file>: validate a draft and store it as a stage file."""
    d = issue_dir(a.issue)
    data = read_json(a.file)
    with locked(d):
        load(d, "work", required=True)
        PUT[a.kind](a, d, data)
        report.write(d)
    print(os.path.join(d, f"{a.kind}.json"))


def cmd_approve(a):
    """sy approve <kind>: record that the user approved a stage file. sy put removes the approval."""
    d = issue_dir(a.issue)
    with locked(d):
        load(d, "work", required=True)
        data = load(d, a.kind, required=True)
        if a.kind == "plan-commits":
            store.refuse_stale_planned_commits(d, data)
        store.save(d, a.kind, {**data, "approved": True})
        report.write(d)
    print(os.path.join(d, f"{a.kind}.json"))
