"""Copertura di tools/errori_ripetuti.py: firma degli errori di ruff e liste vuote."""
import unittest

from tools import errori_ripetuti as er


class RuffTest(unittest.TestCase):
    def test_firma_di_ruff(self):
        feedback = "E501 Line too long (120 > 100)\n  --> src/a.py:10:5\n"
        self.assertEqual(er.firma(feedback), frozenset({("src/a.py", "E501 Line too long (120 > 100)")}))

    def test_firma_di_mypy_e_ruff_insieme(self):
        feedback = ("src/b.py:3: error: Incompatibile  [assignment]\n"
                    "F401 Import inutile\n --> src/c.py:1:1")
        self.assertEqual({f for f, _ in er.firma(feedback)}, {"src/b.py", "src/c.py"})

    def test_ripetuti_con_storico_troppo_corto_e_minimo_zero(self):
        self.assertEqual(er.ripetuti([frozenset()], minimo=2), [])
        self.assertEqual(er.ripetuti([], minimo=0), [])

    def test_liste_andata_e_ritorno(self):
        storico = [frozenset({("a.py", "E1 x")})]
        self.assertEqual(er.da_liste(er.a_liste(storico)), storico)
        self.assertEqual(er.da_liste(None), [])

    def test_istruzione(self):
        self.assertEqual(er.istruzione([]), "")
        self.assertIn("a.py, b.py", er.istruzione(["a.py", "b.py"]))


if __name__ == "__main__":
    unittest.main()
