import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import sonar_falsi_positivi

SEGNO = "NO" + "SONAR"


class TestSonarFalsiPositivi(unittest.TestCase):
    def test_comando_che_non_centra(self):
        self.assertIsNone(sonar_falsi_positivi.decidi("ls -la", ""))
        self.assertIsNone(sonar_falsi_positivi.decidi(None, None))

    def test_lettura_di_sonar_permessa(self):
        comando = "curl -s https://sonarcloud.io/api/rules/show?key=python:S5131"
        self.assertIsNone(sonar_falsi_positivi.decidi(comando, ""))

    def test_falso_positivo_bloccato(self):
        comando = "curl -X POST https://sonarcloud.io/api/issues/do_transition -d transition=falsepositive"
        self.assertEqual(sonar_falsi_positivi.decidi(comando, "")[0], "blocca")

    def test_non_si_corregge_bloccato(self):
        comando = "curl -X POST https://sonarcloud.io/api/issues/do_transition -d transition=wontfix"
        self.assertEqual(sonar_falsi_positivi.decidi(comando, "")[0], "blocca")

    def test_segno_che_nasconde_bloccato(self):
        risultato = sonar_falsi_positivi.decidi("", "valore = 1  # " + SEGNO)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("correggi il codice", risultato[1])

    def test_codice_normale_permesso(self):
        self.assertIsNone(sonar_falsi_positivi.decidi("", "valore = 1"))

    def test_da_evento_legge_la_scrittura(self):
        evento = {"tool_input": {"file_path": "a.py", "new_string": "x = 1  # " + SEGNO}}
        self.assertEqual(sonar_falsi_positivi.da_evento(evento)[0], "blocca")


if __name__ == "__main__":
    unittest.main()
