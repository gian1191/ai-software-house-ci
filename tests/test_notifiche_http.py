"""Test per tools/notifiche_http.py."""
import json
import tempfile
import unittest
from pathlib import Path

from tools import notifiche
from tools import notifiche_http


class TestNotificheHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs_dir = Path(self.tmp.name)
        self.file_notifiche = self.runs_dir / ".notifiche.json"

        # Inizializza il file notifiche usando la funzione del modulo notifiche
        # (scrive un array JSON vuoto)
        self.file_notifiche.write_text("[]", encoding="utf-8")

    def test_get_vuoto(self):
        codice, dati = notifiche_http.gestisci("GET", "/api/notifiche", self.runs_dir)
        self.assertEqual(codice, 200)
        self.assertEqual(dati.get("da_leggere"), 0)
        self.assertEqual(dati.get("elenco"), [])

    def test_post_tutte(self):
        codice, dati = notifiche_http.gestisci("POST", "/api/notifiche/tutte", self.runs_dir, b"{}")
        self.assertEqual(codice, 200)
        self.assertTrue(dati.get("ok"))

    def test_post_letta_json_invalido(self):
        codice, dati = notifiche_http.gestisci("POST", "/api/notifiche/letta", self.runs_dir, b"non json")
        self.assertEqual(codice, 200)
        self.assertFalse(dati.get("ok"))

    def test_percorso_sconosciuto(self):
        # GET su endpoint POST
        risultato = notifiche_http.gestisci("GET", "/api/notifiche/tutte", self.runs_dir)
        self.assertIsNone(risultato)

        # Percorso completamente sconosciuto
        risultato = notifiche_http.gestisci("GET", "/api/altro", self.runs_dir)
        self.assertIsNone(risultato)

        # Metodo non supportato
        risultato = notifiche_http.gestisci("DELETE", "/api/notifiche", self.runs_dir)
        self.assertIsNone(risultato)


if __name__ == "__main__":
    unittest.main()
