import unittest

from tools import modifica_per_ancora as m

TESTO = "def f():\n    a = 1\n    b = 2\n    return a\n"


class ModificaPerAncoraTest(unittest.TestCase):
    def test_inserisci_dopo_con_rientro(self):
        r = m.inserisci(TESTO, "a = 1", "c = 3")
        self.assertEqual(r, "def f():\n    a = 1\n    c = 3\n    b = 2\n    return a\n")

    def test_rientro_in_piu_conservato(self):
        r = m.inserisci(TESTO, "a = 1", "if a:\n    c = 3")
        self.assertIn("    if a:\n        c = 3\n", r)

    def test_prima(self):
        r = m.inserisci(TESTO, "b = 2", "x = 0", dopo=False)
        self.assertIn("    a = 1\n    x = 0\n    b = 2", r)

    def test_ancora_con_spazi_doppi(self):
        self.assertIsNotNone(m.inserisci(TESTO, "a   =   1", "c = 3"))

    def test_ancora_duplicata(self):
        testo = "x = 1\nx = 1\n"
        self.assertIsNone(m.inserisci(testo, "x = 1", "y"))
        self.assertIn("volte", m.messaggio(testo, "x = 1"))

    def test_ancora_inesistente(self):
        self.assertIsNone(m.inserisci(TESTO, "zzzzzzzzzz", "y"))
        self.assertIn("Nessuna riga", m.messaggio(TESTO, "zzzzzzzzzz"))

    def test_sostituisci_riga(self):
        r = m.sostituisci_riga(TESTO, "b = 2", "b = 20")
        self.assertIn("    b = 20\n", r)

    def test_fallback_contiene_non_scatta_se_corta(self):
        self.assertEqual(m.cerca("valore = 12345\n", "valore"), [])  # 6 caratteri
        self.assertEqual(m.cerca("xx = abcdefgh\n", "abcdefgh"), [0])  # 8 caratteri
        self.assertEqual(m.cerca("xx = abcdefg\n", "abcdefg"), [])  # 7 caratteri


if __name__ == "__main__":
    unittest.main()
