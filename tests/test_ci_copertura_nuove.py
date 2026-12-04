import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class TestCiCoperturaNuove(unittest.TestCase):
    def setUp(self):
        self.testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def test_il_passo_c_e_e_lancia_lo_strumento(self):
        self.assertIn("python -m tools.copertura_righe_nuove", self.testo)
        self.assertIn("python -m tools.copertura_classifica", self.testo)

    def test_per_ora_non_blocca(self):
        passo = self.testo.split("Copertura delle righe nuove")[1]
        self.assertIn("continue-on-error: true", passo)

    def test_parte_solo_sulle_pr(self):
        self.assertIn("github.event_name == 'pull_request'", self.testo)

    def test_sonar_gira_solo_su_main_e_sulle_pr(self):
        passo = self.testo.split("Analisi SonarCloud con copertura")[1].split("with:")[0]
        self.assertIn("github.ref == 'refs/heads/main'", passo)
        self.assertIn("github.event_name == 'pull_request'", passo)


if __name__ == "__main__":
    unittest.main()
