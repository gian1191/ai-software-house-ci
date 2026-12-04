"""Test per tools/allinea_pr.py."""

import unittest

from tools.allinea_pr import da_trattare, decidi, sonar_peggiorato


class TestAllineaPr(unittest.TestCase):
    def test_da_trattare_salta_211_e_rami_non_della_casa_in_ordine(self):
        prs = [
            {"number": 209, "headRefName": "ai-house/x"},
            {"number": 211, "headRefName": "ai-house/y"},
            {"number": 150, "headRefName": "claude/z"},
            {"number": 201, "headRefName": "ai-house/w"},
        ]
        self.assertEqual([p["number"] for p in da_trattare(prs)], [201, 209])

    def test_decidi_chiude_se_gia_in_main(self):
        self.assertEqual(decidi(0, False, True)[0], "chiudi")

    def test_decidi_lascia_se_conflitto_o_non_verdi(self):
        self.assertEqual(decidi(2, True, True)[0], "lascia")
        self.assertEqual(decidi(2, False, False)[0], "lascia")

    def test_decidi_unisce_se_pronta(self):
        self.assertEqual(decidi(1, False, True)[0], "unisci")

    def test_sonar_peggiorato(self):
        self.assertTrue(sonar_peggiorato("success", "failure"))
        self.assertFalse(sonar_peggiorato("failure", "failure"))
        self.assertFalse(sonar_peggiorato("success", "success"))


if __name__ == "__main__":
    unittest.main()
