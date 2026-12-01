"""Section 7 targets on the seed-11 sample."""
import contextlib
import csv
import filecmp
import io
import os
import tempfile
import unittest
from collections import Counter

from master_data_matcher.cli import main
from master_data_matcher.engine import run_evaluate, run_match
from master_data_matcher.generate import write_sample

OUTPUTS = ["scored_pairs.csv", "matches.csv", "review_queue.csv", "merge_plan.csv", "stats.json"]


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        cls.sample = os.path.join(d, "sample")
        write_sample(cls.sample, 11, "customer")
        cls.a = os.path.join(cls.sample, "customers_a.csv")
        cls.b = os.path.join(cls.sample, "customers_b.csv")
        cls.out = os.path.join(d, "match")
        cls.res = run_match(cls.a, cls.b, "customer", cls.out)
        cls.dedupe = os.path.join(d, "dedupe")
        cls.res_d = run_match(cls.a, None, "customer", cls.dedupe)
        cls.truth = read(os.path.join(cls.sample, "truth.csv"))
        cls.by_pair = {(p["id_a"], p["id_b"]): p for p in cls.res["scored"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def decisions(self, category):
        rows = [t for t in self.truth if t["category"] == category]
        return [self.by_pair.get((t["id_a"], t["id_b"]), {"decision": "NONMATCH"})["decision"] for t in rows]

    def test_same_seed_same_bytes(self):
        other = os.path.join(self.tmp.name, "sample2")
        write_sample(other, 11, "customer")
        for name in os.listdir(self.sample):
            self.assertTrue(filecmp.cmp(os.path.join(self.sample, name), os.path.join(other, name), shallow=False))
        out2 = os.path.join(self.tmp.name, "match2")
        run_match(self.a, self.b, "customer", out2)
        for name in OUTPUTS:
            self.assertTrue(filecmp.cmp(os.path.join(self.out, name), os.path.join(out2, name), shallow=False), name)

    def test_row_counts(self):
        self.assertEqual(len(read(self.a)), 266)
        self.assertEqual(len(read(self.b)), 230)
        cats = Counter(t["category"] for t in self.truth)
        self.assertEqual(cats, Counter({"C1": 40, "C2": 40, "C3": 30, "C4": 20, "C5": 20,
                                        "H1": 10, "H2": 10, "H3": 10}))

    def test_planted_details(self):
        a = {r["id"]: r for r in read(self.a)}
        b = {r["id"]: r for r in read(self.b)}
        matches = [t for t in self.truth if t["label"] == "match"]
        equal_tax = sum(1 for t in matches if a[t["id_a"]]["tax_id"] and a[t["id_a"]]["tax_id"] == b[t["id_b"]]["tax_id"])
        self.assertEqual(equal_tax, 60)
        c1 = [t for t in self.truth if t["category"] == "C1"]
        self.assertEqual(sum(1 for t in c1 if not a[t["id_a"]]["address1"]), 8)
        c2 = [t for t in self.truth if t["category"] == "C2"]
        self.assertEqual(sum(1 for t in c2 if b[t["id_b"]]["phone"] in ("555-0000", "(000) 000-0000")), 10)
        for r in list(a.values()) + list(b.values()):
            if r["phone"] and "555" in r["phone"] and len(r["phone"]) > 8:
                self.assertRegex(r["phone"], r"555[-. ]?01\d\d$")

    def test_c1_c2_auto(self):
        self.assertEqual(set(self.decisions("C1")), {"AUTO"})
        self.assertEqual(set(self.decisions("C2")), {"AUTO"})

    def test_c4_c5_review(self):
        self.assertEqual(set(self.decisions("C4")), {"REVIEW"})
        self.assertEqual(set(self.decisions("C5")), {"REVIEW"})

    def test_h1_nonmatch_taxid_conflict(self):
        for t in self.truth:
            if t["category"] == "H1":
                p = self.by_pair[(t["id_a"], t["id_b"])]
                self.assertEqual(p["decision"], "NONMATCH")
                self.assertIn("TAXID_CONFLICT", p["reasons"])

    def test_no_hard_negative_auto(self):
        for cat in ("H1", "H2", "H3"):
            self.assertNotIn("AUTO", self.decisions(cat))

    def test_precision_and_recall(self):
        ev = run_evaluate(self.out, os.path.join(self.sample, "truth.csv"))
        self.assertGreaterEqual(ev["auto_precision"], 0.98)
        self.assertGreaterEqual(ev["recall"], 0.95)

    def test_blocking_pair_completeness(self):
        candidates = set(self.res["candidates"])
        matches = [(t["id_a"], t["id_b"]) for t in self.truth if t["label"] == "match"]
        self.assertGreaterEqual(sum(1 for m in matches if m in candidates) / len(matches), 0.98)

    def test_dedupe_finds_all_groups(self):
        ev = run_evaluate(self.dedupe, os.path.join(self.sample, "truth_dedupe.csv"))
        self.assertEqual((ev["groups_expected"], ev["groups_found"], ev["false_merges"]), (14, 14, 0))
        self.assertEqual(ev["auto_precision"], 1.0)

    def test_demo_prints_section9_items(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["demo", "--out", os.path.join(self.tmp.name, "demo")])
        text = buf.getvalue()
        self.assertEqual(code, 0)
        for needle in ["input sizes: A=266 rows, B=230 rows", "reduction ratio", "AUTO ", "REVIEW ",
                       "NONMATCH ", "sample AUTO pairs:", "top REVIEW pairs:", "dedupe groups found 14 of 14",
                       "auto precision", "review rate", "files written:"]:
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
