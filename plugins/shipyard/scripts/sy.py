#!/usr/bin/env python3
"""sy: the command line of the shipyard plugin. Each stage module in shipyard/stages registers its own subcommands.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, sys

from shipyard import VERSION, ShipyardError, stages


def main():
    ap = argparse.ArgumentParser(prog="sy.py", description=f"shipyard {VERSION}")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def sub(name, fn, help_, issue=True):
        p = sp.add_parser(name, help=help_)
        if issue:
            p.add_argument("--issue", type=int, required=True)
        p.set_defaults(fn=fn)
        return p

    put = sub("put", stages.cmd_put, f"validate and store a stage file: {', '.join(stages.PUT)}")
    put.add_argument("kind", choices=list(stages.PUT))
    put.add_argument("file")
    sub("approve", stages.cmd_approve, "record that the user approved a stage file").add_argument(
        "kind", choices=stages.APPROVABLE)
    for m in stages.MODULES:
        if hasattr(m, "register"):
            m.register(sub, put)
    a = ap.parse_args()
    try:
        a.fn(a)
    except ShipyardError as ex:
        sys.exit(f"shipyard: {ex}")


if __name__ == "__main__":
    main()
