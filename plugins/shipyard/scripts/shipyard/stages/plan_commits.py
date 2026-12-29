"""Plan-commits: stores plan-commits.json."""
from .. import store
from ..schemas import validate_plan_commits


def put_plan_commits(a, d, data):
    validate_plan_commits(data)
    store.save(d, "plan-commits", {**data, "approved": a.approved})


PUT = {"plan-commits": put_plan_commits}


def register(sub, put):
    put.add_argument("--approved", action="store_true", help="plan-commits only: the user approved it")
