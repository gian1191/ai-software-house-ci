#!/usr/bin/env python3
"""Test per l'endpoint /api/pr-aperte di visual_office.py"""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

# Aggiunge tools al path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import visual_office


class TestApiPRAperte(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Avvia il server di prova su una porta libera
        cls.server = visual_office.ThreadingHTTPServer(("127.0.0.1", 0), visual_office.make_handler(Path("."), Path("templates")))
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        # Aspetta che il server sia pronto
        time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=1)

    def test_endpoint_pr_aperte_restituisce_200_e_json_valido(self):
        # Mock di pr_aperte_elenco.elenco per restituire dati controllati
        dati_finti = [
            {"numero": 42, "titolo": "Fix bug login", "ramo": "fix/login", "url": "https://github.com/x/y/pull/42", "creata": "2024-01-15T10:00:00Z"},
            {"numero": 43, "titolo": "Add feature X", "ramo": "feat/x", "url": "https://github.com/x/y/pull/43", "creata": "2024-01-16T12:00:00Z"},
        ]
        with patch("visual_office.pr_aperte_elenco.elenco", return_value=dati_finti):
            import urllib.request
            req = urllib.request.Request(f"{self.base_url}/api/pr-aperte")
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("Content-Type"), "text/plain; charset=utf-8")
                body = resp.read().decode("utf-8")
                dati = json.loads(body)
                self.assertEqual(dati, dati_finti)


if __name__ == "__main__":
    unittest.main()
