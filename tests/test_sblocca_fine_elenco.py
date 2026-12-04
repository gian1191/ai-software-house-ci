import unittest

from tools import sblocca_attese


class TestFineElenco(unittest.TestCase):
    def test_fine_elenco(self):
        self.assertEqual(sblocca_attese.fine_elenco("a e b sono unite in main"), 5)
        self.assertEqual(sblocca_attese.fine_elenco("a in main; poi"), 1)
        self.assertIsNone(sblocca_attese.fine_elenco("solo a"))

    def test_dipendenze_come_prima(self):
        self.assertEqual(sblocca_attese.dipendenze("dopo 2a e sonar-22b in main; poi"), ["2a", "sonar-22b"])
        self.assertEqual(sblocca_attese.dipendenze("dopo x, y e z sono unite in main"), ["x", "y", "z"])


if __name__ == "__main__":
    unittest.main()
