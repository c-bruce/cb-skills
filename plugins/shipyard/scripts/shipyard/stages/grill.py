"""Grill: stores grill.json."""
from .. import store
from ..schemas import validate_grill


def put_grill(a, d, data):
    validate_grill(data)
    store.save(d, "grill", {**data, "approved": False})


PUT = {"grill": put_grill}
