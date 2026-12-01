import contextlib
import csv
import io
import os
import tempfile
import unittest

from master_data_matcher.cli import main
from master_data_matcher.engine import (COLUMNS, assign_one_to_one, clusters, run_match, run_resolve,
                                        survivorship, write_csv)
from tests import cust


def pair(a, b, score):
    return {"id_a": a, "id_b": b, "score": score, "decision": "AUTO", "reasons": []}


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run_cli(*args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(list(args))


class TestAssignment(unittest.TestCase):
    def test_conflict_gives_lost_assignment(self):
        scored = [pair("A1", "B1", 99.0), pair("A2", "B1", 95.0)]
        assign_one_to_one(scored)
        self.assertEqual(scored[0]["decision"], "AUTO")
        self.assertEqual((scored[1]["decision"], scored[1]["reasons"]), ("REVIEW", ["LOST_ASSIGNMENT"]))

    def test_tie_breaks_by_id(self):
        scored = sorted([pair("A1", "B2", 99.0), pair("A1", "B1", 99.0)],
                        key=lambda p: (-p["score"], p["id_a"], p["id_b"]))
        assign_one_to_one(scored)
        self.assertEqual([(p["id_b"], p["decision"]) for p in scored], [("B1", "AUTO"), ("B2", "REVIEW")])


class TestMerge(unittest.TestCase):
    def test_survivor_most_fields(self):
        a = cust("A-1", name="Acme", created="2020-01-01")
        b = cust("A-2", name="Acme", phone="2015550101", city="Ambervale", created="2024-01-01")
        self.assertEqual(survivorship([a, b], "customer")[0], "A-2")

    def test_tie_breaks_created_then_id(self):
        a = cust("A-2", name="Acme", created="2021-01-01")
        b = cust("A-1", name="Acme", created="2022-01-01")
        self.assertEqual(survivorship([a, b], "customer")[0], "A-2")
        c = cust("A-3", name="Acme", created="2021-01-01")
        self.assertEqual(survivorship([c, a], "customer")[0], "A-2")

    def test_field_fill_most_common_then_smallest(self):
        s = cust("A-1", name="Acme", city="X", state="IL", postal="10001", address1="1 Oak St", created="2020-01-01")
        m1 = cust("A-2", name="Acme", email="y@acme.example")
        m2 = cust("A-3", name="Acme", email="x@acme.example", tax_id="11-1111111")
        m3 = cust("A-4", name="Acme", email="y@acme.example", tax_id="22-2222222")
        survivor, taken = survivorship([s, m1, m2, m3], "customer")
        self.assertEqual(survivor, "A-1")
        self.assertEqual(taken, {"email": "y@acme.example", "tax_id": "11-1111111"})

    def test_clusters_union_find(self):
        self.assertEqual(clusters([("A3", "A4"), ("A1", "A2"), ("A2", "A3")]), [["A1", "A2", "A3", "A4"]])


class DedupeFixture(unittest.TestCase):
    """A-1 and A-2 are the same (AUTO); A-3 shares only address and phone with A-2 (REVIEW)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.path = os.path.join(self.dir, "a.csv")
        rows = [["A-1", "Acme Dental Supply", "1 Oak St", "Ambervale", "IL", "10001", "(201) 555-0101", "", "", "2020-01-01"],
                ["A-2", "ACME DENTAL SUPPLY INC", "1 Oak Street", "Ambervale", "IL", "10001", "201-555-0101", "", "", "2021-01-01"],
                ["A-3", "Zenith Optical Group", "1 Oak St", "Ambervale", "IL", "10001", "201.555.0101", "z@zen.example", "", "2022-01-01"]]
        write_csv(self.path, COLUMNS["customer"], rows)
        self.out = os.path.join(self.dir, "out")
        self.res = run_match(self.path, None, "customer", self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def decisions(self, rows):
        path = os.path.join(self.dir, "decisions.csv")
        write_csv(path, ["pair_id", "decision"], rows)
        return path

    def review_id(self):
        return read(os.path.join(self.out, "review_queue.csv"))[0]["pair_id"]


class TestDedupeAndResolve(DedupeFixture):
    def test_no_chain_through_review(self):
        decisions = {(p["id_a"], p["id_b"]): p["decision"] for p in self.res["pairs"]}
        self.assertEqual(decisions[("A-1", "A-2")], "AUTO")
        self.assertEqual(decisions[("A-2", "A-3")], "REVIEW")
        plan = read(os.path.join(self.out, "merge_plan.csv"))
        self.assertEqual(sorted(r["member_id"] for r in plan), ["A-1", "A-2"])

    def test_resolve_accept_merges(self):
        run_resolve(self.out, self.decisions([[p, "accept"] for p in
                                              [r["pair_id"] for r in read(os.path.join(self.out, "review_queue.csv"))]]))
        plan = read(os.path.join(self.out, "merge_plan.csv"))
        self.assertEqual(sorted(r["member_id"] for r in plan), ["A-1", "A-2", "A-3"])
        keep = [r for r in plan if r["action"] == "KEEP"][0]
        # A-3 has the most filled fields (it has an email), so it survives.
        self.assertEqual((keep["survivor_id"], keep["fields_taken_from_others"]), ("A-3", ""))
        self.assertTrue(any("ACCEPTED" in m["reasons"] for m in read(os.path.join(self.out, "matches.csv"))))

    def test_resolve_reject_does_not_merge(self):
        run_resolve(self.out, self.decisions([[self.review_id(), "reject"]]))
        plan = read(os.path.join(self.out, "merge_plan.csv"))
        self.assertEqual(sorted(r["member_id"] for r in plan), ["A-1", "A-2"])
        self.assertEqual(len(read(os.path.join(self.out, "matches.csv"))), 1)

    def test_resolve_bad_pair_id_exits_2(self):
        self.assertEqual(run_cli("resolve", "--out", self.out, "--decisions",
                                 self.decisions([["P999999", "accept"]])), 2)

    def test_input_file_unchanged(self):
        with open(self.path, "rb") as f:
            before = f.read()
        run_resolve(self.out, self.decisions([[self.review_id(), "accept"]]))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)


class TestCliErrors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file(self):
        self.assertEqual(run_cli("match", "--a", os.path.join(self.dir, "nope.csv"), "--kind", "customer",
                                 "--out", self.dir), 2)

    def test_missing_column(self):
        path = os.path.join(self.dir, "a.csv")
        write_csv(path, ["id", "name"], [["A-1", "Acme"]])
        self.assertEqual(run_cli("match", "--a", path, "--kind", "customer", "--out", self.dir), 2)

    def test_duplicate_id(self):
        path = os.path.join(self.dir, "a.csv")
        write_csv(path, COLUMNS["customer"], [["A-1"] + [""] * 9, ["A-1"] + [""] * 9])
        self.assertEqual(run_cli("match", "--a", path, "--kind", "customer", "--out", self.dir), 2)

    def test_bad_option(self):
        with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stderr(io.StringIO()):
            main(["match", "--a", "x.csv", "--kind", "customer", "--out", self.dir, "--auto", "high"])
        self.assertEqual(ctx.exception.code, 2)
        path = os.path.join(self.dir, "a.csv")
        write_csv(path, COLUMNS["customer"], [["A-1"] + [""] * 9])
        self.assertEqual(run_cli("match", "--a", path, "--kind", "customer", "--out", self.dir,
                                 "--auto", "70", "--review", "80"), 2)


if __name__ == "__main__":
    unittest.main()
