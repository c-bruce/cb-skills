"""The shipyard library behind sy.py. Stdlib only."""

VERSION = "1.3.0"


class ShipyardError(Exception):
    """A problem to report to the user. sy.py prints it as 'shipyard: <message>' and exits with status 1."""
