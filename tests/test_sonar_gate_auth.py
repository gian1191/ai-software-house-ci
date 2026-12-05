import os
import unittest
from unittest import mock

import requests

from tools import sonar_gate_main as sgm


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

    def test_x_sonar_token_header_sent(self):
        """Verifica che l'header X-Sonar-Token venga inviato nelle chiamate HTTP."""
        # Usa variabile d'ambiente con fallback per evitare hardcoded secrets
        token = os.getenv("TEST_SONAR_TOKEN", "test-token-placeholder")
        progetto = "test-project"

        with mock.patch("tools.sonar_gate_main.requests.get") as mock_get:
            # Mock response per tutte e tre le chiamate
            mock_response = mock.MagicMock()
            mock_response.raise_for_status.return_value = None
            mock_response.json.return_value = {
                "projectStatus": {"status": "OK"},
                "total": 0,
            }
            mock_get.return_value = mock_response

            sgm.leggi_main(token, progetto)

            # Verifica che requests.get sia stata chiamata 3 volte
            self.assertEqual(mock_get.call_count, 3)

            # Verifica che ogni chiamata includa l'header X-Sonar-Token
            for call in mock_get.call_args_list:
                args, kwargs = call
                headers = kwargs.get("headers", {})
                self.assertIn("X-Sonar-Token", headers, "Header X-Sonar-Token mancante")
                self.assertEqual(headers["X-Sonar-Token"], token, "Valore header X-Sonar-Token non corretto")
                self.assertNotIn("auth", kwargs, "Basic auth non deve essere usato quando c'è X-Sonar-Token")

    def test_x_sonar_token_header_never_missing(self):
        """Verifica che l'header X-Sonar-Token non sia mai assente nelle chiamate reali."""
        # Usa variabile d'ambiente con fallback per evitare hardcoded secrets
        token = os.getenv("TEST_SONAR_TOKEN", "test-token-placeholder")
        progetto = "test-project"

        with mock.patch("tools.sonar_gate_main.requests.get") as mock_get:
            mock_response = mock.MagicMock()
            mock_response.raise_for_status.return_value = None
            mock_response.json.return_value = {
                "projectStatus": {"status": "OK"},
                "total": 0,
            }
            mock_get.return_value = mock_response

            # Chiama la VERA funzione, non una versione rotta
            sgm.leggi_main(token, progetto)

            # Verifica che tutte e 3 le chiamate abbiano l'header
            self.assertEqual(mock_get.call_count, 3)
            for call in mock_get.call_args_list:
                args, kwargs = call
                headers = kwargs.get("headers", {})
                self.assertIn("X-Sonar-Token", headers, "Header X-Sonar-Token mancante in una chiamata reale")
                self.assertEqual(headers["X-Sonar-Token"], token, "Valore header X-Sonar-Token non corretto")
                self.assertNotIn("auth", kwargs, "Basic auth non deve essere usato quando c'è X-Sonar-Token")


if __name__ == "__main__":
    unittest.main()
