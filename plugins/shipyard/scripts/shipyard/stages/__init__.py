"""The stages. A module registers its own subcommands with register(sub, put), if it has any, and the kinds of
stage file that it stores through `sy put` in its PUT dict."""
import os

from .. import report
from ..store import issue_dir, load, locked, read_json
from . import grill, implement, plan, review, setup

MODULES = (setup, grill, plan, implement, review)
PUT = {kind: fn for m in MODULES for kind, fn in getattr(m, "PUT", {}).items()}


def cmd_put(a):
    """sy put <kind> <file>: validate a draft and store it as a stage file."""
    d = issue_dir(a.issue)
    data = read_json(a.file)
    with locked(d):
        load(d, "work", required=True)
        PUT[a.kind](a, d, data)
        report.write(d)
    print(os.path.join(d, f"{a.kind}.json"))
