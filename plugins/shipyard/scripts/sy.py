#!/usr/bin/env python3
"""sy: the command line of the shipyard plugin. Each stage module in shipyard/stages registers its own subcommands.
Stdlib only. Runs git and gh with argument lists, never a shell."""
import argparse, sys

from shipyard import VERSION, ShipyardError, stages


def main():
    parser = argparse.ArgumentParser(prog="sy.py", description=f"shipyard {VERSION}")
    commands = parser.add_subparsers(dest="cmd", required=True)

    def add_command(name, handler, help_, issue=True, parent=commands):
        command = parent.add_parser(name, help=help_)
        if issue:
            command.add_argument("--issue", type=int, required=True)
        command.set_defaults(handler=handler)
        return command

    put = add_command("put", stages.cmd_put, f"validate and store a stage file: {', '.join(stages.PUT)}")
    put.add_argument("kind", choices=list(stages.PUT))
    put.add_argument("file")
    begin = commands.add_parser("begin", help="print whether a stage can start, and what the user must choose first; "
                                              "changes nothing").add_subparsers(dest="stage", required=True)
    begin = {stage: add_command(stage, stages.cmd_begin, f"whether {stage} can start", parent=begin)
             for stage in stages.BEGIN}
    input_ = commands.add_parser("input", help="write what a stage reads about the issue, and print its path"
                                 ).add_subparsers(dest="stage", required=True)
    input_ = {stage: add_command(stage, stages.cmd_input, f"write {stage}-input.json", parent=input_)
              for stage in stages.INPUT}
    for module in stages.MODULES:
        module.register(add_command, begin, input_)
    args = parser.parse_args()
    try:
        args.handler(args)
    except ShipyardError as ex:
        sys.exit(f"shipyard: {ex}")


if __name__ == "__main__":
    main()
