"""Plan commits: stores plan-commits.json."""
from .. import store
from ..schemas import validate_plan_commits
from ..store import load


def put_plan_commits(a, d, data):
    validate_plan_commits(data, load(d, "grill", required=True))
    store.save(d, "plan-commits", {"commits": data["commits"], "approved": False}, inputs=["grill"])


PUT = {"plan-commits": put_plan_commits}
