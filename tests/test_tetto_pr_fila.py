import unittest

from tools import tetto_pr_fila


class TettoPrFilaTest(unittest.TestCase):
    def test_sotto_il_tetto_parte(self):
        self.assertIsNone(tetto_pr_fila.motivo_fermo("sonar-1-prova", 4, 5))

    def test_tetto_raggiunto_si_ferma_anche_per_i_rifacimenti(self):
        for nome in ("sonar-1-prova", "unisci-giro", "chiudi-pr-vecchie", "rilavora-pr-310"):
            self.assertEqual(tetto_pr_fila.motivo_fermo(nome, 5, 5), f"fila ferma: 5 PR aperte (tetto 5), non parte {nome}")

    def test_numero_sconosciuto_non_ferma(self):
        self.assertIsNone(tetto_pr_fila.motivo_fermo("sonar-1-prova", None, 5))

    def test_tetto_predefinito_cinque(self):
        self.assertIsNone(tetto_pr_fila.motivo_fermo("x", 4))
        self.assertIn("5 PR aperte", tetto_pr_fila.motivo_fermo("x", 5))


if __name__ == "__main__":
    unittest.main()
