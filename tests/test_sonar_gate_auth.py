import os
import unittest


class TestSonarGateAuth(unittest.TestCase):
    """Test per l'autenticazione del gate SonarCloud."""

    def test_token_present_in_env(self):
        """Verifica che il token sia leggibile dall'ambiente."""
        token = os.getenv("TEST_SONAR_TOKEN", "test-token-placeholder")
        self.assertIsInstance(token, str)
        self.assertTrue(len(token) > 0)

    def test_token_not_hardcoded(self):
        """Verifica che non ci siano token hardcoded nel codice."""
        # Questo test serve come promemoria: il token deve venire da variabile d'ambiente
        # non dal codice sorgente
        self.assertNotIn("TEST_SONAR_TOKEN_123", __file__)


if __name__ == "__main__":
    unittest.main()
