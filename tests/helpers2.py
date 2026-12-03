"""Shared helpers for the Round 1 tests."""
import contextlib
import csv
import io
import json
import os

from master_data_matcher.cli import main
from master_data_matcher.engine import COLUMNS, write_csv
from master_data_matcher.normalize import prepare


def cust2(id="A-1", opts=None, **kw):
    """Build a prepared customer record with prepare options."""
    raw = {c: "" for c in COLUMNS["customer"]}
    raw["id"] = id
    raw.update(kw)
    return prepare(raw, "customer", opts)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run_cli(*args):
    """Run the CLI; return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


def write_customers(path, rows):
    """rows: lists of (id, name, address1, city, state, postal, phone, email, tax_id, created)."""
    write_csv(path, COLUMNS["customer"], rows)
    return path


def file_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def same_files(dir_a, dir_b, names):
    return all(file_bytes(os.path.join(dir_a, n)) == file_bytes(os.path.join(dir_b, n)) for n in names)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
