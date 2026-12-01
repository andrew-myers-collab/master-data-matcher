import unittest

from master_data_matcher.blocking import block_keys, candidate_pairs, reduction_ratio
from tests import cust


def shared(a, b):
    return sorted(k.split("|")[0] for k in set(block_keys(a, "customer")) & set(block_keys(b, "customer")))


class TestBlocking(unittest.TestCase):
    def test_blk1_only(self):
        a = cust("A-1", name="Robert Dental", postal="10001", state="IL", phone="(201) 555-0101")
        b = cust("B-1", name="Robert Optical", postal="10001-2222", state="OH", phone="(302) 555-0199")
        self.assertEqual(shared(a, b), ["BLK1"])
        self.assertEqual(candidate_pairs([a], [b], "customer")[0], [("A-1", "B-1")])

    def test_blk2_only(self):
        a = cust("A-1", name="Acme Dental", postal="10001", state="IL", phone="(201) 555-0101")
        b = cust("B-1", name="Zenith Optical", postal="20002", state="OH", phone="302-555-0101")
        self.assertEqual(shared(a, b), ["BLK2"])
        self.assertEqual(candidate_pairs([a], [b], "customer")[0], [("A-1", "B-1")])

    def test_blk3_only(self):
        a = cust("A-1", name="Robert Supply", postal="10001", state="IL", phone="(201) 555-0101")
        b = cust("B-1", name="Rupert Optical", postal="20002", state="IL", phone="(302) 555-0199")
        self.assertEqual(shared(a, b), ["BLK3"])
        self.assertEqual(candidate_pairs([a], [b], "customer")[0], [("A-1", "B-1")])

    def test_no_shared_key_no_pair(self):
        a = cust("A-1", name="Acme Supply", postal="10001", state="IL", phone="(201) 555-0101")
        b = cust("B-1", name="Zenith Optical", postal="20002", state="OH", phone="(302) 555-0199")
        self.assertEqual(candidate_pairs([a], [b], "customer"), ([], 0))

    def test_oversize_block_skipped_and_counted(self):
        recs_a = [cust("A-%d" % i, phone="(201) 555-0101") for i in range(3)]
        recs_b = [cust("B-%d" % i, phone="(202) 555-0101") for i in range(3)]
        self.assertEqual(candidate_pairs(recs_a, recs_b, "customer", 8), ([], 1))
        pairs, skipped = candidate_pairs(recs_a, recs_b, "customer", 9)
        self.assertEqual((len(pairs), skipped), (9, 0))
        # Dedupe: 4 records give 6 pairs.
        recs = [cust("A-%d" % i, phone="(201) 555-0101") for i in range(4)]
        self.assertEqual(candidate_pairs(recs, None, "customer", 5), ([], 1))
        self.assertEqual(len(candidate_pairs(recs, None, "customer", 6)[0]), 6)

    def test_reduction_ratio(self):
        self.assertAlmostEqual(reduction_ratio(10, 10, 20), 0.95)
        self.assertAlmostEqual(reduction_ratio(9, 10), 0.8)


if __name__ == "__main__":
    unittest.main()
