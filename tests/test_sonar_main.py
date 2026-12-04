import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import sonar_main  # noqa: E402

ISSUE = {"type": "BUG", "severity": "MAJOR", "rule": "javascript:S9383",
         "component": "gian1191_ai-software-house:templates/office/a.js", "line": 7, "message": "Promessa non gestita"}
PUNTO = {"securityCategory": "weak-cryptography", "component": "gian1191_ai-software-house:tools/x.py",
         "line": 3, "message": "Controlla l'uso"}


class TestSonarMain(unittest.TestCase):
    def test_niente_segnalazioni_stringa_vuota(self):
        self.assertEqual(sonar_main.riassunto([], []), "")

    def test_una_riga_per_segnalazione(self):
        testo = sonar_main.riassunto([ISSUE], [PUNTO])
        self.assertEqual(len(testo.splitlines()), 2)
        self.assertIn("templates/office/a.js:7", testo)
        self.assertIn("PUNTO SICUREZZA", testo)

    def test_usa_il_progetto_giusto(self):
        self.assertEqual(sonar_main.PROGETTO, "gian1191_ai-software-house")


if __name__ == "__main__":
    unittest.main()
