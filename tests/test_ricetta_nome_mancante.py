"""Ricetta F821, caso reale della sessione 222843 del 19/11 (import notifiche_http tolto per errore)."""
import unittest

from tools import ricetta_nome_mancante

REALE = (
    "F821 Undefined name `notifiche_http`\n"
    "    --> tools/visual_office.py:1371:38\n"
    "     |\n"
)


class RicettaNomeMancante(unittest.TestCase):
    def test_nome_e_file_nella_ricetta(self):
        testo = ricetta_nome_mancante.istruzione(REALE)
        self.assertIn("notifiche_http", testo)
        self.assertIn("tools/visual_office.py riga 1371", testo)
        self.assertIn("import", testo)

    def test_altri_errori_nessuna_istruzione(self):
        self.assertEqual(ricetta_nome_mancante.istruzione("E501 riga lunga\n --> a.py:1:1"), "")

    def test_nessun_duplicato(self):
        self.assertEqual(ricetta_nome_mancante.istruzione(REALE * 3).count("- "), 1)

    def test_ricette_mypy_la_include(self):
        from tools import ricette_mypy
        self.assertIn("notifiche_http", ricette_mypy.istruzione(REALE))


if __name__ == "__main__":
    unittest.main()
