import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
RAPPORTO = "coverage-reports/coverage-python.xml"


class CiCopertura(unittest.TestCase):
    def setUp(self):
        self.testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def test_i_test_girano_dentro_coverage_e_scrivono_il_rapporto(self):
        self.assertIn("python -m coverage run -m unittest discover -s tests", self.testo)
        self.assertIn(f"python -m coverage xml -o {RAPPORTO}", self.testo)

    def test_il_rapporto_viene_conservato(self):
        self.assertIn(f"path: {RAPPORTO}", self.testo)

    def test_sonar_riceve_lo_stesso_rapporto(self):
        self.assertIn(f"-Dsonar.python.coverage.reportPaths={RAPPORTO}", self.testo)
        self.assertIn("-Dsonar.projectKey=gian1191_ai-software-house", self.testo)

    def test_il_passo_sonar_salta_senza_segreto_e_il_token_viene_dai_segreti(self):
        self.assertIn("env.SONAR_TOKEN != ''", self.testo)
        self.assertIn("${{ secrets.SONAR_TOKEN }}", self.testo)
        self.assertNotIn("sonar.token=", self.testo)

    def test_le_azioni_nuove_sono_fissate_con_il_codice_del_commit(self):
        for riga in self.testo.splitlines():
            if "uses:" in riga and any(n in riga for n in ("checkout", "setup-python", "upload-artifact", "sonarqube-scan-action")):
                versione = riga.split("@", 1)[1].split()[0]
                self.assertRegex(versione, r"^[0-9a-f]{40}$", riga)

    def test_coverage_e_nelle_dipendenze_bloccate(self):
        self.assertIn("coverage==", (RADICE / "requirements.txt").read_text(encoding="utf-8"))
        self.assertIn("\ncoverage==", (RADICE / "requirements-ci.txt").read_text(encoding="utf-8"))

    def test_sonar_vede_tutta_la_storia(self):
        self.assertIn("fetch-depth: 0", self.testo)

    def test_sonar_della_pr_aspetta_il_gate_cosi_la_ci_rossa_ferma_la_promozione(self):
        # Sviluppo passa da Sonar solo con il giro della PR sviluppo→main, che aspetta il verdetto.
        passo = self.testo.split("Analisi SonarCloud con copertura", 1)[1].split("- name:", 1)[0]
        self.assertIn("-Dsonar.qualitygate.wait=${{ github.event_name == 'pull_request' }}", passo)

    def test_i_js_dell_ufficio_sono_fuori_dalla_copertura(self):
        self.assertIn("templates/**/*.js", self.testo)


if __name__ == "__main__":
    unittest.main()
