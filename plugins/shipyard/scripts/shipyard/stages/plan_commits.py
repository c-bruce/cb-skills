"""Plan-commits: what an earlier run left, and plan-commits.json."""
import os

from .. import ShipyardError, store
from ..schemas import validate_plan_commits
from ..store import load, read_json

CHOICES = ("continue", "plan_again", "new_grill", "not_now")


def draft_state(d):
    """What the draft of an unfinished run holds: "spec", or "commits" when it has both. None without a draft."""
    path = os.path.join(d, "plan-commits.draft.json")
    if not os.path.exists(path):
        return None
    draft = read_json(path)
    if not isinstance(draft, dict) or not draft.get("spec"):
        raise ShipyardError(f"{path} has no spec")
    return "commits" if draft.get("commits") else "spec"


def begin(a, d):
    """Planning can always start. The user chooses how when an earlier run left a draft or a stored file."""
    draft, plan_commits = draft_state(d), load(d, "plan-commits")
    stored = plan_commits and ("approved" if plan_commits["approved"] else "not_approved")
    if draft or stored == "not_approved":
        choices = CHOICES
    elif stored:
        choices = [c for c in CHOICES if c != "continue"]
    else:
        choices = []
    return {"choices": choices, "setup": not os.path.exists(os.path.join(d, "work.json")),
            "draft": draft, "stored": stored}


def put_plan_commits(a, d, data):
    validate_plan_commits(data)
    store.save(d, "plan-commits", {**data, "approved": a.approved})


PUT = {"plan-commits": put_plan_commits}
BEGIN = {"plan-commits": begin}


def register(sub, put, begin, input_):
    put.add_argument("--approved", action="store_true", help="plan-commits only: the user approved it")
