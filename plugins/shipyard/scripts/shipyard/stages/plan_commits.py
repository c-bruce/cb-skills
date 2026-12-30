"""Plan-commits: what an earlier run left, the input of the skill, and plan-commits.json."""
import os

from .. import ShipyardError, report, store
from ..schemas import validate_plan_commits
from ..store import find_issue_dir, load, locked, read_json

CHOICES = ("continue", "plan_again", "new_grill", "not_now")


def load_draft(d):
    """The draft of an unfinished run: its spec, and its commits when they are planned. None without a draft."""
    path = os.path.join(d, "plan-commits.draft.json")
    if not os.path.exists(path):
        return None
    draft = read_json(path)
    if not isinstance(draft, dict) or not draft.get("spec"):
        raise ShipyardError(f"{path} has no spec")
    return draft


def begin(a, d):
    """Planning can always start. The user chooses how when an earlier run left a draft or a stored file."""
    draft, plan_commits = load_draft(d), load(d, "plan-commits")
    stored = plan_commits and ("approved" if plan_commits["approved"] else "not_approved")
    if draft or stored == "not_approved":
        choices = CHOICES
    elif stored:
        choices = [c for c in CHOICES if c != "continue"]
    else:
        choices = []
    return {"choices": choices, "setup": not os.path.exists(os.path.join(d, "work.json")),
            "draft": draft and ("commits" if draft.get("commits") else "spec"), "stored": stored}


def plan_commits_input(a, d, begun):
    """What the skill reads. spec and commits are what the user's choice keeps from the draft, or with no draft from
    the stored file. They are null for what the run must still make."""
    choices = begun["choices"]
    if a.choice and a.choice not in choices:
        raise ShipyardError(f"{a.choice} is not a choice now; sy begin plan-commits gives the choices")
    if choices and not a.choice:
        raise ShipyardError(f"an earlier run left something, and the user must choose how to go on: {', '.join(choices)}")
    work = load(d, "work")
    kept = {} if a.choice in (None, "new_grill") else load_draft(d) or load(d, "plan-commits")
    commits = kept.get("commits") if a.choice == "continue" else None
    return {"issue": work["issue"], "checks": work["checks"], "spec": kept.get("spec"), "commits": commits or None}


def put_plan_commits(d, data):
    validate_plan_commits(data)
    store.save(d, "plan-commits", {**data, "approved": False})


def cmd_approve(a):
    """Record that the user approved the stored file."""
    d = find_issue_dir(a.issue)
    load(d, "work", required=True)  # before locked(), which makes the folder: sy init needs a clean working tree
    with locked(d):
        store.save(d, a.kind, {**load(d, a.kind, required=True), "approved": True})
        report.write(d)


PUT = {"plan-commits": put_plan_commits}
BEGIN = {"plan-commits": begin}
INPUT = {"plan-commits": plan_commits_input}


def register(add_command, begin, input_):
    input_["plan-commits"].add_argument("--choice", choices=[c for c in CHOICES if c != "not_now"],
                                        help="what the user chose, when sy begin gives choices")
    add_command("approve", cmd_approve, "record that the user approved the stored file").add_argument(
        "kind", choices=["plan-commits"])
