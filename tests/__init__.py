"""Shared test helpers."""
from master_data_matcher.engine import COLUMNS
from master_data_matcher.normalize import prepare


def cust(id="A-1", **kw):
    """Build a prepared customer record; unspecified fields are empty."""
    raw = {c: "" for c in COLUMNS["customer"]}
    raw["id"] = id
    raw.update(kw)
    return prepare(raw, "customer")


def item(id="IA-1", **kw):
    raw = {c: "" for c in COLUMNS["item"]}
    raw["id"] = id
    raw.update(kw)
    return prepare(raw, "item")
