"""L'ufficio rilancia solo su richiesta ben fatta e solo sessioni ferme o in errore."""

import json
import tempfile
import time
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tools import visual_office


class TestOfficeRilancia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        runs = Path(self.tmp.name)
        sessione = runs / "s1"
        sessione.mkdir()
        evento = {"phase": "session_start", "session": "s1", "project": "p", "ts": time.time()}
        (sessione / "events.jsonl").write_text(json.dumps(evento) + "\n", encoding="utf-8")
        office = visual_office.Office(runs)
        office.scan()
        self.server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, visual_office.TEMPLATES))
        self.server.office = office
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.fine)

    def fine(self):
        self.server.shutdown()
        self.thread.join(timeout=2)

    def invia(self, corpo, intestazioni=None):
        porta = self.server.server_address[1]
        richiesta = urllib.request.Request(f"http://127.0.0.1:{porta}/api/rilancia", data=json.dumps(corpo).encode(),
                                           headers=intestazioni or {}, method="POST")
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, json.load(risposta)
        except urllib.error.HTTPError as err:
            return err.code, json.load(err)

    def test_senza_intestazione_e_rifiutata(self):
        codice, dati = self.invia({"session": "s1"})
        self.assertEqual(codice, 400)
        self.assertFalse(dati["ok"])

    def test_nome_con_percorso_e_rifiutato(self):
        codice, _ = self.invia({"session": "../s1"}, {"X-Ufficio": "1"})
        self.assertEqual(codice, 400)

    def test_sessione_non_ferma_non_si_rilancia(self):
        codice, dati = self.invia({"session": "s1"}, {"X-Ufficio": "1"})
        self.assertEqual(codice, 409)
        self.assertIn("non serve", dati["testo"])


if __name__ == "__main__":
    unittest.main()
