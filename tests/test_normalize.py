import unittest

from master_data_matcher.normalize import (address_keys, name_key, phone_key, postal5, soundex,
                                           state_key, tax_key)


class TestNormalize(unittest.TestCase):
    def test_nrm01_name_three_inputs(self):
        self.assertEqual(name_key("Acme Supply, Inc."), "acme supply")
        self.assertEqual(name_key("ZENITH INTL MFG CO"), "zenith international manufacturing")
        self.assertEqual(name_key("Bluefin Dist. & Svcs, LLC"), "bluefin distribution and services")

    def test_nrm02_address_three_inputs(self):
        self.assertEqual(address_keys("12 N Main St Ste 4"), ("12 north main street", "12"))
        self.assertEqual(address_keys("400 Oak Blvd., Apt 7B"), ("400 oak boulevard", "400"))
        self.assertEqual(address_keys("One Harbor Pkwy"), ("one harbor parkway", ""))

    def test_nrm03_phone_three_inputs(self):
        self.assertEqual(phone_key("(217) 555-0142"), "2175550142")
        self.assertEqual(phone_key("217.555.0142 x"), "2175550142")
        self.assertEqual(phone_key("555-0142"), "")

    def test_nrm04_postal_state_tax_three_inputs(self):
        self.assertEqual([postal5("62701"), postal5("6270"), postal5(" 62701 ")], ["62701", "", "62701"])
        self.assertEqual([state_key("il"), state_key(" IL "), state_key("Ill")], ["IL", "IL", ""])
        self.assertEqual([tax_key("12-3456789"), tax_key("12345678"), tax_key("")], ["123456789", "", ""])

    def test_legal_suffix_removal(self):
        for raw in ["Acme Corp", "Acme Corporation", "Acme Ltd.", "Acme Company", "Acme Co. Inc"]:
            self.assertEqual(name_key(raw), "acme")
        self.assertEqual(name_key("Acme LLP"), "acme")
        # L.L.C. splits into single letters; that is a known limit.
        self.assertEqual(name_key("ACME, L.L.C."), "acme l l c")

    def test_ampersand(self):
        self.assertEqual(name_key("Fox & Hound"), name_key("Fox and Hound"))
        self.assertEqual(name_key("Fox&Hound"), "fox and hound")

    def test_accent_fold(self):
        self.assertEqual(name_key("Café Médical Ltée"), "cafe medical ltee")
        self.assertEqual(name_key("ÅNGSTRÖM"), "angstrom")

    def test_suite_removal(self):
        self.assertEqual(address_keys("12 Main St Suite 400")[0], "12 main street")
        self.assertEqual(address_keys("12 Main St Unit B")[0], "12 main street")
        self.assertEqual(address_keys("12 Main St #4 Ste 4")[0], "12 main street 4")

    def test_phone_eleven_digits(self):
        self.assertEqual(phone_key("+1 217 555 0142"), "2175550142")
        self.assertEqual(phone_key("22175550142"), "")

    def test_invalid_phone_555_0000(self):
        self.assertEqual(phone_key("(217) 555-0000"), "")
        self.assertEqual(phone_key("(000) 000-0000"), "")
        self.assertEqual(phone_key("777-777-7777"), "")

    def test_postal_zip_plus4(self):
        self.assertEqual(postal5("62701-1234"), "62701")
        self.assertEqual(postal5("627011234"), "62701")


class TestSoundex(unittest.TestCase):
    def test_robert_rupert(self):
        self.assertEqual(soundex("Robert"), "R163")
        self.assertEqual(soundex("Robert"), soundex("Rupert"))

    def test_tymczak(self):
        self.assertEqual(soundex("Tymczak"), "T522")

    def test_pfister(self):
        self.assertEqual(soundex("Pfister"), "P236")

    def test_ashcraft_h_skip(self):
        self.assertEqual(soundex("Ashcraft"), "A261")

    def test_empty(self):
        self.assertEqual(soundex(""), "")
        self.assertEqual(soundex("123"), "")


if __name__ == "__main__":
    unittest.main()
