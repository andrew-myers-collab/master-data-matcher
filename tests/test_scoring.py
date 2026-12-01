import unittest

from master_data_matcher.scoring import addr_sim, decide, name_sim, round1, score_customer
from tests import cust

PHONE = "(201) 555-0101"


class TestSimilarity(unittest.TestCase):
    def test_identical_names(self):
        self.assertEqual(name_sim("acme dental supply", "acme dental supply"), 1.0)

    def test_known_pair_exact_value(self):
        # R = 2*17/38 (common block "acme dental suppl"), J = 2/4.
        value = name_sim("acme dental supply", "acme dental supplies")
        self.assertAlmostEqual(value, 0.6 * 34 / 38 + 0.4 * 0.5, places=12)
        self.assertAlmostEqual(value, 0.7368421, places=7)

    def test_street_without_house_number(self):
        a = cust(address1="Oak St", city="Ambervale", postal="10001")
        b = cust(address1="12 Oak Street", city="Ambervale", postal="10001")
        # street_sim = R("oak street", "12 oak street") = 20/23; city 1.0; postal 1.0.
        self.assertAlmostEqual(addr_sim(a, b), 0.60 * 20 / 23 + 0.15 + 0.25, places=12)

    def test_state_mismatch_halves_addr_sim(self):
        a = cust(address1="12 Oak St", city="Ambervale", state="IL", postal="10001")
        b = cust(address1="12 Oak Street", city="Ambervale", state="IL", postal="10001")
        c = cust(address1="12 Oak Street", city="Ambervale", state="OH", postal="10001")
        self.assertEqual(addr_sim(a, b), 1.0)
        self.assertEqual(addr_sim(a, c), 0.5)


class TestScore(unittest.TestCase):
    def test_missing_address_reweights(self):
        a = cust(name="Acme Dental Supply", phone=PHONE)
        b = cust(name="Acme Dental Supplies", phone=PHONE)
        sc = score_customer(a, b)
        n = name_sim("acme dental supply", "acme dental supplies")
        self.assertIsNone(sc["addr_sim"])
        self.assertEqual(sc["components"], 2)
        self.assertEqual(sc["score"], round1(100 * (0.50 * n + 0.15) / 0.65))
        self.assertEqual(sc["score"], 79.8)  # (0.5 * 0.7368421 + 0.15) / 0.65 = 0.79757

    def test_missing_phone_reweights(self):
        a = cust(name="Acme Dental Supply", address1="12 Oak St", phone="555-0000")
        b = cust(name="Acme Dental Supplies", address1="12 Oak St", phone=PHONE)
        sc = score_customer(a, b)
        n = name_sim("acme dental supply", "acme dental supplies")
        self.assertIsNone(sc["phone_sim"])
        self.assertEqual(sc["components"], 2)
        # addr_sim = 0.60 street + 0.15 city ("" vs "" ratio 1.0) + 0.25 * 0 postal = 0.75
        self.assertEqual(sc["score"], round1(100 * (0.50 * n + 0.35 * 0.75) / 0.85))

    def test_rounding_half_up(self):
        self.assertEqual(round1(12.25), 12.3)
        self.assertEqual(round1(74.75), 74.8)
        self.assertEqual(round1(74.74), 74.7)
        self.assertEqual(round1(0.05), 0.1)

    def test_flr1_phone_postal_floor(self):
        a = cust(name="Acme Dental Supply", address1="1 Oak St", postal="10001", phone=PHONE)
        b = cust(name="Zenith Optical Group", address1="1 Oak St", postal="10001", phone=PHONE)
        sc = score_customer(a, b)
        self.assertEqual(sc["score"], 75.0)
        self.assertEqual(sc["reasons"], ["PHONE_POSTAL"])

    def test_flr2_tax_floor(self):
        a = cust(name="Acme Dental Supply", tax_id="12-3456789")
        b = cust(name="Zenith Optical Group", tax_id="123456789")
        sc = score_customer(a, b)
        self.assertEqual(sc["score"], 75.0)
        self.assertEqual(sc["reasons"], ["TAXID_EQUAL"])

    def test_vet1_beats_floors(self):
        common = dict(name="Acme Dental Supply", address1="1 Oak St", postal="10001", phone=PHONE)
        sc = score_customer(cust(tax_id="12-3456789", **common), cust(tax_id="98-7654321", **common))
        self.assertEqual(sc["score"], 60.0)
        self.assertEqual(sc["reasons"], ["PHONE_POSTAL", "TAXID_CONFLICT"])
        self.assertEqual(decide(sc)[0], "NONMATCH")

    def test_single_component_never_auto(self):
        sc = score_customer(cust(name="Acme Dental Supply"), cust(name="ACME DENTAL SUPPLY INC"))
        self.assertEqual((sc["score"], sc["components"]), (100.0, 1))
        self.assertEqual(decide(sc), ("REVIEW", ["FEW_COMPONENTS"]))


class TestDecision(unittest.TestCase):
    def sc(self, score, name=1.0, comps=3):
        return {"score": score, "name_sim": name, "components": comps, "reasons": []}

    def test_auto_boundary(self):
        self.assertEqual(decide(self.sc(91.9))[0], "REVIEW")
        self.assertEqual(decide(self.sc(92.0))[0], "AUTO")

    def test_review_boundary(self):
        self.assertEqual(decide(self.sc(74.9))[0], "NONMATCH")
        self.assertEqual(decide(self.sc(75.0))[0], "REVIEW")

    def test_name_guard(self):
        self.assertEqual(decide(self.sc(95.0, name=0.84)), ("REVIEW", ["NAME_GUARD"]))
        self.assertEqual(decide(self.sc(95.0, name=0.85)), ("AUTO", []))

    def test_custom_thresholds(self):
        self.assertEqual(decide(self.sc(85.0), auto=80.0, review=60.0)[0], "AUTO")


if __name__ == "__main__":
    unittest.main()
