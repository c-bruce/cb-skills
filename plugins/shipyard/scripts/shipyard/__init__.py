"""The shipyard library behind sy.py. Stdlib only."""

import json, os

PLUGIN_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
with open(os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
    VERSION = json.load(f)["version"]


class ShipyardError(Exception):
    """A problem to report to the user. sy.py prints it as 'shipyard: <message>' and exits with status 1."""


class End(ShipyardError):
    """The reason why a stage cannot start. `sy begin` prints it as "end" and exits with status 0."""
