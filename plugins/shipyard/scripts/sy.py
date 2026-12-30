#!/usr/bin/env python3
"""sy: the command line of the shipyard plugin. Each stage module in shipyard/stages registers its own subcommands.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, sys

from shipyard import VERSION, ShipyardError, stages


def main():
    ap = argparse.ArgumentParser(prog="sy.py", description=f"shipyard {VERSION}")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def sub(name, fn, help_, issue=True, to=sp):
        p = to.add_parser(name, help=help_)
        if issue:
            p.add_argument("--issue", type=int, required=True)
        p.set_defaults(fn=fn)
        return p

    put = sub("put", stages.cmd_put, f"validate and store a stage file: {', '.join(stages.PUT)}")
    put.add_argument("kind", choices=list(stages.PUT))
    put.add_argument("file")
    begin = sp.add_parser("begin", help="print whether a stage can start, and what the user must choose first; "
                                        "changes nothing").add_subparsers(dest="stage", required=True)
    begin = {stage: sub(stage, stages.cmd_begin, f"whether {stage} can start", to=begin) for stage in stages.BEGIN}
    input_ = sp.add_parser("input", help="write what a stage reads about the issue, and print its path"
                           ).add_subparsers(dest="stage", required=True)
    input_ = {stage: sub(stage, stages.cmd_input, f"write {stage}-input.json", to=input_) for stage in stages.INPUT}
    for m in stages.MODULES:
        m.register(sub, put, begin, input_)
    a = ap.parse_args()
    try:
        a.fn(a)
    except ShipyardError as ex:
        sys.exit(f"shipyard: {ex}")


if __name__ == "__main__":
    main()
