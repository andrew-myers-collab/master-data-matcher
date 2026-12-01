import os
import tempfile
import unittest

from master_data_matcher.engine import run_match
from master_data_matcher.generate import write_sample
from master_data_matcher.scoring import decide, score_item
from tests import item


class TestItemProfile(unittest.TestCase):
    def test_part_number_exact(self):
        a = item("IA-1", description="Stainless Mirror 5 in", mfr_part="DMK-1234567")
        b = item("IB-1", description="STAINLESS MIRROR 5IN", mfr_part="DMK1234567")
        sc = score_item(a, b)
        self.assertEqual(sc["addr_sim"], 1.0)
        self.assertEqual(sc["components"], 2)

    def test_part_ratio_threshold(self):
        a = item("IA-1", description="Mini Probe 6 in", mfr_part="DMK1234567")
        near = item("IB-1", description="Mini Probe 6 in", mfr_part="DMK1234568")
        far = item("IB-2", description="Mini Probe 6 in", mfr_part="DMK1234598")
        self.assertAlmostEqual(score_item(a, near)["addr_sim"], 0.9)
        self.assertEqual(score_item(a, far)["addr_sim"], 0.0)
        self.assertEqual(decide(score_item(a, near))[0], "AUTO")

    def test_description_only_is_review_at_most(self):
        a = item("IA-1", description="Mini Probe 6 in", mfr_part="DMK1234567")
        b = item("IB-1", description="mini probe 6 in")
        sc = score_item(a, b)
        self.assertEqual((sc["score"], sc["components"]), (100.0, 1))
        self.assertEqual(decide(sc), ("REVIEW", ["FEW_COMPONENTS"]))

    def test_item_sample_run(self):
        with tempfile.TemporaryDirectory() as d:
            paths = write_sample(d, 11, "item")
            self.assertEqual(sorted(os.path.basename(p) for p in paths), ["items_a.csv", "items_b.csv", "truth.csv"])
            res = run_match(paths[0], paths[1], "item", os.path.join(d, "out"))
            with open(paths[2], encoding="utf-8") as f:
                truth = [line.strip().split(",") for line in f.readlines()[1:]]
            by_pair = {(p["id_a"], p["id_b"]): p["decision"] for p in res["scored"]}
            i3 = [by_pair.get((t[0], t[1]), "NONMATCH") for t in truth if t[3] == "I3"]
            self.assertEqual(len(i3), 10)
            self.assertNotIn("AUTO", i3)
            i1 = [by_pair.get((t[0], t[1])) for t in truth if t[3] == "I1"]
            self.assertEqual(set(i1), {"AUTO"})


if __name__ == "__main__":
    unittest.main()
