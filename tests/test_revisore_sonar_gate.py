import unittest

from tools.revisore_controlli import tutto_ok
from tools.revisore_sonar_gate import sezione_gate_sonar


class TestSezioneGateSonar(unittest.TestCase):
    def test_tema_non_pr_non_lancia_niente(self):
        chiamate = []
        self.assertIsNone(sezione_gate_sonar("prova", "/x", lambda c, d: chiamate.append(c) or (0, "")))
        self.assertEqual(chiamate, [])

    def test_gate_verde(self):
        testo = sezione_gate_sonar("pr-5", "/x", lambda c, d: (0, "ok"))
        self.assertIn("superato", testo)
        self.assertTrue(tutto_ok(testo))

    def test_la_copertura_informativa_si_vede_e_non_boccia(self):
        testo = sezione_gate_sonar("pr-5", "/x", lambda c, d: (0, "Informativa (non blocca): new_coverage: valore 10"))
        self.assertIn("new_coverage", testo)
        self.assertTrue(tutto_ok(testo))

    def test_gate_rosso_fa_scattare_il_non_superati(self):
        testo = sezione_gate_sonar("pr-5", "/x", lambda c, d: (1, "new_security_rating: valore 5"))
        self.assertIn("new_security_rating: valore 5", testo)
        self.assertFalse(tutto_ok(testo))

    def test_il_numero_della_pr_passa_al_comando(self):
        visti = []
        sezione_gate_sonar("pr-123", "/x", lambda c, d: visti.append(c) or (0, ""))
        self.assertEqual(visti[0][-2:], ["pr", "123"])

    def test_sonar_non_letto_non_e_non_superato(self):
        for uscita in (
            "Sonar non raggiungibile: rete giù",
            "SONAR_TOKEN mancante: non posso leggere il Quality Gate",
            "Sonar su PR 5: Sonar non ha ancora un'analisi da leggere (riprova tra qualche minuto)",
            "non eseguito: timeout",
            "",
        ):
            testo = sezione_gate_sonar("pr-5", "/x", lambda c, d, u=uscita: (1, u))
            self.assertIn("non letto:", testo)
            self.assertNotIn("NON superati", testo)
            self.assertTrue(tutto_ok(testo))


if __name__ == "__main__":
    unittest.main()
