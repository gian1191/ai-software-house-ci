import unittest

from tools import sblocca_attese


class TestRigaInAttesa(unittest.TestCase):
    def test_riga_valida(self):
        self.assertEqual(sblocca_attese.riga_in_attesa("# a/2.txt (IN ATTESA: dopo a/1 in main; poi)"),
                         ("a/2.txt", "dopo a/1 in main; poi"))

    def test_righe_non_valide(self):
        for riga in ("a/2.txt", "# commento", "# a/2.txt senza", "# due parole.txt (IN ATTESA: x)",
                     "# a/2.txt (IN ATTESA: manca la chiusa"):
            self.assertIsNone(sblocca_attese.riga_in_attesa(riga), riga)


if __name__ == "__main__":
    unittest.main()
