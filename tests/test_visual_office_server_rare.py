"""Rami rari del server HTTP dell'ufficio: errori di rete ignorati, tipi di file, file mancanti, rotte con mock."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tools import visual_office


class ServerRare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        cls.server = visual_office.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.handler = cls.server.RequestHandlerClass

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def chiedi(self, percorso, metodo="GET", corpo=None, intestazioni=None):
        richiesta = urllib.request.Request(self.base + percorso, data=corpo, method=metodo,
                                           headers=intestazioni or {})
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, json.loads(risposta.read() or b"{}")
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read() or b"{}")

    def test_errori_di_rete_non_vanno_nel_log(self):
        with mock.patch("sys.exc_info", return_value=(BrokenPipeError, BrokenPipeError(), None)), \
                mock.patch("http.server.ThreadingHTTPServer.handle_error") as base:
            self.server.handle_error(None, ("127.0.0.1", 1))
        base.assert_not_called()

    def test_altri_errori_vanno_al_gestore_normale(self):
        with mock.patch("sys.exc_info", return_value=(ValueError, ValueError(), None)), \
                mock.patch("http.server.ThreadingHTTPServer.handle_error") as base:
            self.server.handle_error(None, ("127.0.0.1", 1))
        base.assert_called_once()

    def test_tipi_di_file_ammessi(self):
        attesi = {"a.css": "text/css; charset=utf-8", "a.json": "application/json; charset=utf-8",
                  "a.png": "image/png", "a.bin": "application/octet-stream"}
        gestore = self.handler.__new__(self.handler)
        for nome, tipo in attesi.items():
            self.assertEqual(gestore._safe_content_type(Path(nome)), tipo)

    def test_percorso_con_errore_di_sistema_non_ammesso(self):
        gestore = self.handler.__new__(self.handler)
        finto = mock.Mock()
        finto.resolve.side_effect = OSError("giro di link")
        self.assertFalse(gestore._allowed_path(finto))

    def test_notifiche_post_risponde_con_il_gestore(self):
        with mock.patch.object(visual_office.notifiche_http, "gestisci", return_value=(202, {"ok": True})):
            codice, corpo = self.chiedi("/api/notifiche/x", "POST", b"{}", {"X-Ufficio": "1"})
        self.assertEqual((codice, corpo), (202, {"ok": True}))

    def test_unioni_e_fila_usano_i_moduli_della_casa(self):
        with mock.patch.object(visual_office.unioni_stato, "leggi_unioni", return_value={"unioni": []}):
            self.assertEqual(self.chiedi("/api/unioni"), (200, {"unioni": []}))
        with mock.patch.object(visual_office.fila_casa, "con_descrizioni", return_value={"fila": []}):
            self.assertEqual(self.chiedi("/api/fila?session=sess-1"), (200, {"fila": []}))

    def test_errore_pagina_con_log_non_scrivibile(self):
        with mock.patch("builtins.open", side_effect=OSError("disco pieno")):
            codice, corpo = self.chiedi("/api/errore-pagina", "POST", b'{"messaggio": "x"}',
                                        {"X-Ufficio": "1", "Content-Type": "application/json"})
        self.assertEqual((codice, corpo["ok"]), (500, False))

    def test_file_mancante_risponde_404(self):
        gestore = self.handler.__new__(self.handler)
        gestore.send_json = mock.Mock()
        gestore.stream_file(self.runs / "non-esiste.txt")
        gestore.send_json.assert_called_once_with({"error": "non trovato"}, 404)

    def test_send_file_fuori_dalle_cartelle_risponde_404(self):
        gestore = self.handler.__new__(self.handler)
        gestore.send_json = mock.Mock()
        gestore.send_file(Path("/etc/hosts"))
        gestore.send_json.assert_called_once_with({"error": "non trovato"}, 404)


if __name__ == "__main__":
    unittest.main()
