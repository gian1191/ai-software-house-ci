import unittest
from tools.sonar_correzione import ambiente_land


class TestSonarCorrezione(unittest.TestCase):
    def test_testo_correzione_sonar_restituisce_variabile(self):
        # Contiene "sonar" e "segnalazioni"
        self.assertEqual(ambiente_land("Correzione segnalazioni Sonar"), {"SONAR_CORREZIONE": "1"})
        # Contiene "sonar" e "correzione-sonar"
        self.assertEqual(ambiente_land("PR: correzione-sonar per quality gate"), {"SONAR_CORREZIONE": "1"})
        # Contiene "sonar" e "quality gate"
        self.assertEqual(ambiente_land("Fix quality gate Sonar"), {"SONAR_CORREZIONE": "1"})

    def test_testo_normale_restituisce_vuoto(self):
        self.assertEqual(ambiente_land("Aggiornamento documentazione"), {})
        self.assertEqual(ambiente_land("Refactor codice"), {})
        self.assertEqual(ambiente_land("Nuova feature"), {})

    def test_testo_vuoto_restituisce_vuoto(self):
        self.assertEqual(ambiente_land(""), {})
        self.assertEqual(ambiente_land(None), {})  # type: ignore[arg-type]

    def test_maiuscole_minuscole_indifferenti(self):
        self.assertEqual(ambiente_land("SONAR SEGNALAZIONI"), {"SONAR_CORREZIONE": "1"})
        self.assertEqual(ambiente_land("Sonar Correzione-Sonar"), {"SONAR_CORREZIONE": "1"})
        self.assertEqual(ambiente_land("SoNaR QuAlItY GaTe"), {"SONAR_CORREZIONE": "1"})


if __name__ == "__main__":
    unittest.main()
