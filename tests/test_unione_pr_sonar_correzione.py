import unittest

from tools import unione_pr


def _pubblica(richiesta):
    passi = unione_pr.passi_pr(360, "ai-house/x", "/r", richiesta)
    return next(p for p in passi if p["nome"] == "pubblica")["comando"]


class TestPrSonarCorrezione(unittest.TestCase):
    def test_correzione_di_sonar_ha_la_variabile(self):
        comando = _pubblica("Sonar su main è rosso (9 segnalazioni)")
        self.assertIn("SONAR_CORREZIONE=1", comando)
        self.assertEqual(comando[-3:], ["tools/session_sync.sh", "land", "pr-360"])

    def test_pr_normale_resta_com_era(self):
        comando = _pubblica("Revisione")
        self.assertNotIn("SONAR_CORREZIONE=1", comando)
        self.assertEqual(comando[-3:], ["tools/session_sync.sh", "land", "pr-360"])


if __name__ == "__main__":
    unittest.main()
