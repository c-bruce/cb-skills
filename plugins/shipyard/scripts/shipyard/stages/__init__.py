"""The stages. Each module registers its own subcommands with register(add_command, begin, input_), the kinds of
stage file that it stores through `sy put` in its PUT dict, the stage that it checks for `sy begin` in its BEGIN dict,
and what the stage reads, for `sy input`, in its INPUT dict. begin and input_ have the parser of `sy begin` and
`sy input` for each stage: a module adds its own options to them. A stage's begin function also checks its input, so
both parsers need the options that it reads."""
import json, os

from .. import End, report
from ..store import find_issue_dir, load, locked, read_json, write_json
from . import implement, plan_commits, review, setup

MODULES = (setup, plan_commits, implement, review)
PUT = {kind: fn for m in MODULES for kind, fn in getattr(m, "PUT", {}).items()}
BEGIN = {stage: fn for m in MODULES for stage, fn in getattr(m, "BEGIN", {}).items()}
INPUT = {stage: fn for m in MODULES for stage, fn in getattr(m, "INPUT", {}).items()}


def cmd_put(args):
    """sy put <kind> <file>: validate a draft and store it as a stage file."""
    issue_dir = find_issue_dir(args.issue)
    data = read_json(args.file)
    with locked(issue_dir):
        load(issue_dir, "work", required=True)
        PUT[args.kind](issue_dir, data)
        report.write(issue_dir)
    print(os.path.join(issue_dir, f"{args.kind}.json"))


def cmd_begin(args):
    """sy begin <stage>: print whether the stage can start. Takes no lock, because locked() makes the issue folder."""
    try:
        out = {"end": None, **BEGIN[args.stage](args, find_issue_dir(args.issue))}
    except End as ex:
        out = {"end": str(ex), "choices": []}
    print(json.dumps(out, indent=2))


def cmd_input(args):
    """sy input <stage>: write what the stage reads, and print its path. Fails when the stage cannot start."""
    issue_dir = find_issue_dir(args.issue)
    begun = BEGIN[args.stage](args, issue_dir)
    # before locked(), which makes the folder: sy init needs a clean working tree
    load(issue_dir, "work", required=True)
    path = os.path.join(issue_dir, f"{args.stage}-input.json")
    with locked(issue_dir):
        write_json(path, INPUT[args.stage](args, issue_dir, begun))
    print(path)
