import tempfile
import unittest

from tools import rea_tool


class ReaSenzaRifaiTest(unittest.TestCase):
    def test_rifai_non_e_piu_una_parola_di_copia(self):
        self.assertNotIn("rifai", rea_tool.PAROLE_COPIA)

    def test_ordine_rifai_non_fa_partire_rea(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertIsNone(rea_tool.percorso_da_analizzare(f"Rifai lo stesso lavoro come in {cartella}"))

    def test_copia_dell_app_parte_ancora(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(rea_tool.percorso_da_analizzare(f"Copia l'app in {cartella}"), cartella)

    def test_elenco_estensioni_non_app(self):
        for estensione in (".txt", ".py", ".md"):
            self.assertIn(estensione, rea_tool.ESTENSIONI_NON_APP)
        self.assertNotIn(".app", rea_tool.ESTENSIONI_NON_APP)


if __name__ == "__main__":
    unittest.main()
