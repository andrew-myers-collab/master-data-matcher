"""Round 1: dotted suffixes, blank city, shared ids, Canadian postal codes."""
import os
import tempfile
import unittest

from master_data_matcher.engine import InputError, run_evaluate, run_match, run_resolve, write_csv
from master_data_matcher.generate import ROUND1_SEED, generate_round1, write_sample
from master_data_matcher.normalize import name_key, postal5, postal_ca, prepare
from master_data_matcher.scoring import addr_sim, postal_sim, score_customer
from tests.helpers2 import cust2, load_json, read, run_cli, same_files, write_customers

OUTPUTS = ["scored_pairs.csv", "matches.csv", "review_queue.csv", "merge_plan.csv", "stats.json"]
DOT = {"dotted_suffix": True}


class TestDottedSuffix(unittest.TestCase):
    def test_worked_examples(self):
        self.assertEqual(name_key("ACME, L.L.C.", join_dotted=True), "acme")
        self.assertEqual(name_key("Acme LLC", join_dotted=True), "acme")
        self.assertEqual(name_key("A.B.C. Supply Inc.", join_dotted=True), "abc supply")

    def test_side_effect_on_initials(self):
        self.assertEqual(name_key("J.P. Morgan", join_dotted=True), "jp morgan")

    def test_single_abbreviation_not_joined(self):
        self.assertEqual(name_key("St. Louis Supply", join_dotted=True), "st louis supply")
        self.assertEqual(name_key("Acme Co.", join_dotted=True), "acme")

    def test_off_by_default(self):
        self.assertEqual(name_key("ACME, L.L.C."), "acme l l c")
        self.assertEqual(prepare({"name": "ACME, L.L.C.", "address1": "", "city": "", "state": "", "postal": "",
                                  "phone": "", "tax_id": ""}, "customer")["name_key"], "acme l l c")

    def test_pair_score_rises_to_name_sim_one(self):
        kw = dict(address1="1 Oak St", city="Ambervale", state="IL", postal="10001", phone="2015550101")
        undotted = cust2("A-1", name="Acme LLC", **kw)
        off = score_customer(undotted, cust2("B-1", name="Acme, L.L.C.", **kw))
        on = score_customer(cust2("A-1", DOT, name="Acme LLC", **kw), cust2("B-1", DOT, name="Acme, L.L.C.", **kw))
        self.assertLess(off["name_sim"], 1.0)
        self.assertEqual(on["name_sim"], 1.0)
        self.assertGreater(on["score"], off["score"])

    def test_cli_flag_changes_match(self):
        with tempfile.TemporaryDirectory() as d:
            row = ["", "Acme, L.L.C.", "1 Oak St", "Ambervale", "IL", "10001", "", "", "", ""]
            a = write_customers(os.path.join(d, "a.csv"), [["A-1"] + row[1:]])
            b = write_customers(os.path.join(d, "b.csv"), [["B-1", "Acme LLC"] + row[2:]])
            run_cli("match", "--a", a, "--b", b, "--kind", "customer", "--out", os.path.join(d, "off"))
            code, _, _ = run_cli("match", "--a", a, "--b", b, "--kind", "customer", "--out", os.path.join(d, "on"),
                                 "--dotted-suffix")
            self.assertEqual(code, 0)
            off, on = [read(os.path.join(d, x, "scored_pairs.csv"))[0] for x in ("off", "on")]
            self.assertEqual(on["name_sim"], "1.0000")
            self.assertLess(float(off["name_sim"]), 1.0)


def city_pair(city_a="", city_b="", state_a="", state_b=""):
    """Two address records: street ratio 0.8 (abcde vs abcdf), equal postal."""
    def rec(street, city, state):
        return {"street_key": street, "house_no": "", "city_key": city, "state_key": state, "postal5": "10001"}
    return rec("abcde", city_a, state_a), rec("abcdf", city_b, state_b)


class TestBlankCity(unittest.TestCase):
    def test_both_blank(self):
        a, b = city_pair()
        self.assertAlmostEqual(addr_sim(a, b), 0.88, places=9)
        self.assertAlmostEqual(addr_sim(a, b, "legacy"), 0.88, places=9)
        self.assertAlmostEqual(addr_sim(a, b, "exclude"), 0.73 / 0.85, places=9)
        self.assertEqual(round(addr_sim(a, b, "exclude"), 4), 0.8588)

    def test_one_blank(self):
        a, b = city_pair(city_b="ambervale")
        self.assertAlmostEqual(addr_sim(a, b, "legacy"), 0.73, places=9)
        self.assertAlmostEqual(addr_sim(a, b, "exclude"), 0.73 / 0.85, places=9)

    def test_both_filled_agree(self):
        a, b = city_pair("ambervale", "ambervale")
        self.assertEqual(addr_sim(a, b, "legacy"), addr_sim(a, b, "exclude"))
        a, b = city_pair("ambervale", "amberval")
        self.assertEqual(addr_sim(a, b, "legacy"), addr_sim(a, b, "exclude"))

    def test_state_halving_still_applies(self):
        a, b = city_pair(state_a="IL", state_b="OH")
        self.assertAlmostEqual(addr_sim(a, b, "exclude"), 0.73 / 0.85 * 0.5, places=9)
        self.assertAlmostEqual(addr_sim(a, b, "legacy"), 0.44, places=9)

    def test_off_by_default(self):
        a, b = city_pair()
        self.assertEqual(addr_sim(a, b), addr_sim(a, b, "legacy"))
        with tempfile.TemporaryDirectory() as d:
            row = ["Acme Dental", "1 Oak St", "", "IL", "10001", "2015550101", "", "", ""]
            a_path = write_customers(os.path.join(d, "a.csv"), [["A-1"] + row])
            b_path = write_customers(os.path.join(d, "b.csv"), [["B-1"] + row])
            res = run_match(a_path, b_path, "customer", os.path.join(d, "o"))
            self.assertNotIn("options", res["stats"])
            code, _, _ = run_cli("match", "--a", a_path, "--b", b_path, "--kind", "customer",
                                 "--out", os.path.join(d, "p"), "--blank-city", "exclude")
            self.assertEqual(code, 0)
            self.assertEqual(load_json(os.path.join(d, "p", "stats.json"))["options"],
                             {"blank_city": "exclude"})


class TestSharedIds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.dir = self.tmp.name
        acme = ["Acme Dental Supply", "1 Oak St", "Ambervale", "IL", "10001", "(201) 555-0101", "", "", "2020-01-01"]
        acme_b = ["ACME DENTAL SUPPLY INC", "1 Oak Street", "Ambervale", "IL", "10001", "201-555-0101", "", "",
                  "2023-01-01"]
        zen_b = ["Zenith Optical Group", "1 Oak St", "Ambervale", "IL", "10001", "201.555.0101", "z@zen.example",
                 "", "2024-01-01"]
        self.a = write_customers(os.path.join(d, "a.csv"), [["X-1"] + acme])
        self.b = write_customers(os.path.join(d, "b.csv"), [["X-1"] + acme_b, ["X-2"] + zen_b])
        self.out = os.path.join(d, "out")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *extra, out=None):
        return run_cli("match", "--a", self.a, "--b", self.b, "--kind", "customer", "--out", out or self.out, *extra)

    def test_same_id_in_both_lists_matches(self):
        code, _, _ = self.cli("--allow-shared-ids")
        self.assertEqual(code, 0)
        matches = read(os.path.join(self.out, "matches.csv"))
        self.assertEqual([(m["id_a"], m["id_b"]) for m in matches], [("X-1", "X-1")])
        for name in ("scored_pairs.csv", "matches.csv", "review_queue.csv"):
            self.assertNotIn("list", read(os.path.join(self.out, name))[0])

    def test_merge_plan_has_list_column(self):
        self.cli("--allow-shared-ids")
        with open(os.path.join(self.out, "merge_plan.csv"), encoding="utf-8") as f:
            header = f.readline().strip()
        self.assertEqual(header, "cluster_id,survivor_id,member_id,list,action,fields_taken_from_others")
        plan = read(os.path.join(self.out, "merge_plan.csv"))
        self.assertEqual(sorted((r["member_id"], r["list"], r["action"]) for r in plan),
                         [("X-1", "A", "KEEP"), ("X-1", "B", "MERGE")])
        self.assertEqual({r["survivor_id"] for r in plan}, {"X-1"})

    def test_duplicate_inside_one_list_exits_2(self):
        row = ["Acme Dental", "1 Oak St", "", "IL", "10001", "", "", "", ""]
        dup = write_customers(os.path.join(self.dir, "dup.csv"), [["X-1"] + row, ["X-1"] + row])
        code, _, err = run_cli("match", "--a", dup, "--b", self.b, "--kind", "customer", "--out", self.out,
                               "--allow-shared-ids")
        self.assertEqual(code, 2)
        self.assertIn("duplicate id X-1", err)

    def test_no_option_keeps_old_error(self):
        code, _, err = self.cli()
        self.assertEqual(code, 2)
        self.assertIn("ids must be unique across both lists", err)

    def test_resolve_accepts_pair_with_shared_ids(self):
        self.cli("--allow-shared-ids")
        queue = read(os.path.join(self.out, "review_queue.csv"))
        self.assertEqual([(q["id_a"], q["id_b"]) for q in queue], [("X-1", "X-2")])
        decisions = os.path.join(self.dir, "decisions.csv")
        write_csv(decisions, ["pair_id", "decision"], [[queue[0]["pair_id"], "accept"]])
        result = run_resolve(self.out, decisions)
        self.assertEqual((result["accepted"], result["matches"], result["clusters"]), (1, 2, 1))
        plan = read(os.path.join(self.out, "merge_plan.csv"))
        self.assertEqual(sorted((r["member_id"], r["list"]) for r in plan), [("X-1", "A"), ("X-1", "B"), ("X-2", "B")])
        keep = [r for r in plan if r["action"] == "KEEP"]
        self.assertEqual([(r["member_id"], r["list"]) for r in keep], [("X-2", "B")])

    def test_dedupe_mode_unchanged(self):
        plain, flagged = os.path.join(self.dir, "plain"), os.path.join(self.dir, "flagged")
        run_cli("match", "--a", self.b, "--kind", "customer", "--out", plain)
        run_cli("match", "--a", self.b, "--kind", "customer", "--out", flagged, "--allow-shared-ids")
        self.assertTrue(same_files(plain, flagged, OUTPUTS))
        with open(os.path.join(flagged, "merge_plan.csv"), encoding="utf-8") as f:
            self.assertEqual(f.readline().strip(), "cluster_id,survivor_id,member_id,action,fields_taken_from_others")
        self.assertNotIn("options", load_json(os.path.join(flagged, "stats.json")))

    def test_evaluate_uses_ordered_pairs(self):
        truth = os.path.join(self.dir, "truth.csv")
        write_csv(truth, ["id_a", "id_b", "label"], [["X-1", "X-1", "match"]])
        self.cli("--allow-shared-ids")
        res = run_evaluate(self.out, truth)
        self.assertEqual((res["auto_precision"], res["recall"]), (1.0, 1.0))


class TestCanadianPostal(unittest.TestCase):
    def test_key_is_six_characters_upper_case(self):
        self.assertEqual(postal_ca("k1a 0b1"), "K1A0B1")
        self.assertEqual(postal_ca("K1A-0B1"), "K1A0B1")
        rec = cust2("A-1", {"country": "ca"}, name="Acme", postal="k1a 0b1", state="on")
        self.assertEqual((rec["postal5"], rec["state_key"]), ("K1A0B1", "ON"))

    def test_same_area_different_unit(self):
        self.assertEqual(postal_sim("K1A0B1", "K1A0B1"), 1.0)
        self.assertEqual(postal_sim("K1A0B1", "K1A5C2"), 0.5)
        self.assertEqual(postal_sim("K1A0B1", "M5V3L9"), 0.0)

    def test_us_input_under_ca_gives_empty_key(self):
        self.assertEqual(postal_ca("10001"), "")
        self.assertEqual(postal_ca("10001-1234"), "")
        self.assertEqual(postal_ca("K1A 0B"), "")
        self.assertEqual(cust2("A-1", {"country": "ca"}, name="Acme", postal="10001")["postal5"], "")

    def test_province_halving(self):
        def rec(state):
            return {"street_key": "abcde", "house_no": "", "city_key": "ottawa", "state_key": state,
                    "postal5": "K1A0B1"}
        same, other = addr_sim(rec("ON"), rec("ON")), addr_sim(rec("ON"), rec("QC"))
        self.assertAlmostEqual(other, same * 0.5, places=9)

    def test_us_default_unchanged(self):
        self.assertEqual(cust2("A-1", name="Acme", postal="K1A 0B1")["postal5"], "")
        self.assertEqual(cust2("A-1", name="Acme", postal="10001-1234")["postal5"], "10001")
        self.assertEqual(cust2("A-1", {"country": "us"}, name="Acme", postal="10001-1234")["postal5"], "10001")
        self.assertEqual(postal5("10001-1234"), "10001")

    def test_ca_blocking_and_cli(self):
        with tempfile.TemporaryDirectory() as d:
            row = ["Maple Dental Supply", "1 Oak St", "Ottawa", "ON", "K1A 0B1", "", "", "", ""]
            a = write_customers(os.path.join(d, "a.csv"), [["A-1"] + row])
            b = write_customers(os.path.join(d, "b.csv"), [["B-1"] + row[:4] + ["k1a0b1"] + row[5:]])
            code, _, _ = run_cli("match", "--a", a, "--b", b, "--kind", "customer", "--out", d + "/o",
                                 "--country", "ca")
            self.assertEqual(code, 0)
            pairs = read(os.path.join(d, "o", "scored_pairs.csv"))
            self.assertEqual(len(pairs), 1)
            self.assertEqual(pairs[0]["decision"], "AUTO")
            self.assertEqual(load_json(os.path.join(d, "o", "stats.json"))["options"], {"country": "ca"})
            with self.assertRaises(InputError):
                run_match(a, b, "customer", d + "/p", country="mx")


class TestRound1Sample(unittest.TestCase):
    def test_sample_files_match_generator(self):
        with tempfile.TemporaryDirectory() as d:
            write_sample(d, ROUND1_SEED, "round1")
            for name in ("round1_a.csv", "round1_b.csv", "round1_truth.csv"):
                with open(os.path.join(d, name), "rb") as f1, \
                        open(os.path.join("samples", "round1", name), "rb") as f2:
                    # Git may check out the committed file with CRLF, so compare with line ends normalized.
                    self.assertEqual(f1.read().replace(b"\r\n", b"\n"), f2.read().replace(b"\r\n", b"\n"), name)

    def test_generator_is_deterministic_and_shares_ids(self):
        a1, b1, t1 = generate_round1(ROUND1_SEED)
        a2, b2, t2 = generate_round1(ROUND1_SEED)
        self.assertEqual((a1, b1, t1), (a2, b2, t2))
        self.assertTrue({r["id"] for r in a1} & {r["id"] for r in b1})

    def test_extended_demo_shows_each_option(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run_cli("demo", "--extended", "--out", d)
            self.assertEqual(code, 0)
            self.assertIn("extended: Round 1 options", out)
            self.assertIn("+ dotted suffix", out)
            self.assertIn("+ blank city exclude", out)
            code, plain, _ = run_cli("demo", "--out", os.path.join(d, "plain"))
            self.assertNotIn("extended", plain)


if __name__ == "__main__":
    unittest.main()
