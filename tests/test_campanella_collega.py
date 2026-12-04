"""Test per l'integrazione della campanella notifiche in visual_office."""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import visual_office


class TestCampanellaCollega(unittest.TestCase):
    def test_file_contiene_import_e_chiamate(self):
        """Verifica che visual_office.py contenga l'import e le chiamate a notifiche_http."""
        testo = Path(__file__).resolve().parent.parent / "tools" / "visual_office.py"
        contenuto = testo.read_text(encoding="utf-8")
        self.assertIn("from tools import notifiche_http", contenuto)
        self.assertIn('notifiche_http.gestisci("GET"', contenuto)
        self.assertIn('notifiche_http.gestisci("POST"', contenuto)

    def test_server_risponde_api_notifiche(self):
        """Avvia il server e verifica che /api/notifiche risponda 200 con da_leggere=0."""
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            office = visual_office.Office(runs_dir)
            office.scan()
            server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, visual_office.TEMPLATES))
            server.office = office
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{port}/api/notifiche"
                with urllib.request.urlopen(url, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    dati = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(dati.get("da_leggere"), 0)
            finally:
                server.shutdown()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
