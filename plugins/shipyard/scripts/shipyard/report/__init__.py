"""The report: .shipyard/<n>/report.html, made again after each change."""
import os

from .. import store
from .render import render

KINDS = ("work", "plan-commits", "review", "stop")


def write(issue_dir, progress=None):
    """Render .shipyard/<n>/report.html from the stage files and the commits. Returns its path."""
    progress = progress or store.progress(issue_dir)
    files = {k: store.load(issue_dir, k, required=(k == "work")) for k in KINDS}
    path = os.path.join(issue_dir, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(files, progress, store.stages(issue_dir, progress)))
    return path
