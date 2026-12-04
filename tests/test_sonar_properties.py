import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


def _leggi():
    valori = {}
    testo = (RADICE / "sonar-project.properties").read_text(encoding="utf-8")
    for riga in testo.splitlines():
        riga = riga.strip()
        if riga and not riga.startswith("#") and "=" in riga:
            chiave, valore = riga.split("=", 1)
            valori[chiave.strip()] = valore.strip()
    return valori


class TestSonarProperties(unittest.TestCase):
    def test_versione_python_e_codifica_dichiarate(self):
        valori = _leggi()
        self.assertEqual(valori["sonar.python.version"], "3.14")
        self.assertEqual(valori["sonar.sourceEncoding"], "UTF-8")

    def test_progetto_giusto(self):
        valori = _leggi()
        self.assertEqual(valori["sonar.projectKey"], "gian1191_ai-software-house")
        self.assertEqual(valori["sonar.organization"], "gian1191")

    def test_prove_separate_dal_codice(self):
        valori = _leggi()
        self.assertEqual(valori["sonar.tests"], "tests")
        self.assertNotIn("tests", valori["sonar.sources"].split(","))


if __name__ == "__main__":
    unittest.main()
