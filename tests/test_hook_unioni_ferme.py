import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "hooks"))
import unioni_ferme


class UnioniFerme(unittest.TestCase):
    def test_stop_presente_avvisa(self):
        r = unioni_ferme.decidi("Sonar peggiorato\naltro", True, True, False)
        self.assertEqual(r[0], "avvisa")
        self.assertIn("Sonar peggiorato", r[1])

    def test_pr_aperte_senza_job_avvisa(self):
        self.assertEqual(unioni_ferme.decidi("", False, True, False)[0], "avvisa")

    def test_tutto_a_posto_via_libera(self):
        self.assertIsNone(unioni_ferme.decidi("", True, True, False))
        self.assertIsNone(unioni_ferme.decidi("", False, False, False))

    def test_gia_avvisato(self):
        self.assertIsNone(unioni_ferme.decidi("x", False, True, True))


if __name__ == "__main__":
    unittest.main()
