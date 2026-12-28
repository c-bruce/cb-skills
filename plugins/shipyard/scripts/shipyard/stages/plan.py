"""Plan: stores plan.json."""
from .. import store
from ..schemas import validate_plan
from ..store import load


def put_plan(a, d, data):
    validate_plan(data, load(d, "grill", required=True))
    store.save(d, "plan", {"commits": data["commits"], "approved": False}, inputs=["grill"])


PUT = {"plan": put_plan}
