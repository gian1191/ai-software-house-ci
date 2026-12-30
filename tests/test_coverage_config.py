import tomllib
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class TestConfigurazioneCoverage(unittest.TestCase):
    def setUp(self):
        dati = tomllib.loads((RADICE / "pyproject.toml").read_text(encoding="utf-8"))
        self.coverage = dati["tool"]["coverage"]

    def test_percorsi_relativi_per_sonar(self):
        self.assertTrue(self.coverage["run"]["relative_files"])

    def test_si_misura_il_codice_e_non_le_prove(self):
        self.assertIn("tools/*", self.coverage["run"]["include"])
        self.assertIn("tests/*", self.coverage["report"]["omit"])

    def test_le_prove_lasciano_i_dati_per_il_loro_conto(self):
        self.assertIn("tests/*", self.coverage["run"]["include"])
        self.assertNotIn("tests/*", self.coverage["run"]["omit"])

    def test_i_percorsi_misurati_esistono(self):
        for voce in self.coverage["run"]["include"]:
            percorso = voce.removesuffix("/*")
            self.assertTrue((RADICE / percorso).exists(), voce)

    def test_i_file_in_radice_sono_misurati(self):
        for file in ("orchestrator.py", "model_gateway.py", "start_house.py"):
            self.assertIn(file, self.coverage["run"]["include"])

    def test_si_misura_quello_che_sonar_analizza(self):
        sonar = (RADICE / "sonar-project.properties").read_text(encoding="utf-8")
        for voce in self.coverage["run"]["include"]:
            self.assertIn(voce.removesuffix("/*"), sonar, voce)

if __name__ == "__main__":
    unittest.main()
