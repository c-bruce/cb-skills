"""Where the plugin is, and how to read its files. For the tests of the skills, agents and docs."""
import os

PLUGIN = os.path.join(os.path.dirname(__file__), "..")


def read(*path):
    with open(os.path.join(PLUGIN, *path), encoding="utf-8") as f:
        return f.read()
