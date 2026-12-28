"""The report: .shipyard/<n>/report.html, made again after each change."""
import os

from .. import store
from .render import render

KINDS = ("work", "grill", "plan-commits", "review", "stop")


def write(d, prog=None):
    """Render .shipyard/<n>/report.html from the stage files and the commits. Returns its path."""
    prog = prog or store.progress(d)
    files = {k: store.load(d, k, required=(k == "work")) for k in KINDS}
    p = os.path.join(d, "report.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(render(files, prog, store.stages(d, prog)))
    return p
