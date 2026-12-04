"""Ufficio: ultimi rami rari (flusso SSE, rilancio fallito, richiesta storta, file che si accorcia, avvio)."""
import itertools
import json
import socket
import tempfile
import threading
import unittest
import urllib.request
from io import BytesIO
from pathlib import Path
from unittest import mock

from tools import visual_office


class Ufficio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        cls.server = visual_office.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.porta = cls.server.server_address[1]
        cls.handler = cls.server.RequestHandlerClass

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_risposta_non_oggetto_json_non_si_legge(self):
        with mock.patch.object(visual_office.json, "loads", return_value=[1]):
            self.assertIsNone(visual_office._readable_json("{}"))

    def test_revisioni_e_fila(self):
        for percorso in ("/api/revisioni", "/api/fila"):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.porta}{percorso}", timeout=5) as r:
                self.assertEqual(r.status, 200)

    def test_richiesta_con_versione_http_sconosciuta_si_chiude(self):
        with socket.create_connection(("127.0.0.1", self.porta), timeout=5) as s:
            s.sendall(b"GET / HTTP/9.9\r\nHost: localhost\r\n\r\n")
            dati = s.recv(200)
        self.assertTrue(dati)

    def test_fila_di_una_sessione(self):
        url = f"http://127.0.0.1:{self.porta}/api/fila?session=x"
        with urllib.request.urlopen(url, timeout=5) as r:
            self.assertEqual(r.status, 200)

    def test_percorso_senza_is_relative_to_usa_il_ripiego(self):
        gestore = self.handler.__new__(self.handler)
        finto = mock.Mock()
        risolto = mock.Mock()
        risolto.is_relative_to.side_effect = AttributeError
        risolto.parents = [visual_office.TEMPLATES.resolve()]
        finto.resolve.return_value = risolto
        self.assertTrue(gestore._allowed_path(finto))

    def test_file_che_si_accorcia_mentre_si_invia(self):
        gestore = self.handler.__new__(self.handler)
        percorso = mock.Mock()
        percorso.suffix = ".bin"
        percorso.name = "x.bin"
        percorso.stat.return_value.st_size = 100
        percorso.open.return_value = BytesIO(b"abc")
        gestore.send_response = gestore.send_header = gestore.end_headers = mock.Mock()
        gestore.wfile = BytesIO()
        gestore.stream_file(percorso)
        self.assertEqual(gestore.wfile.getvalue(), b"abc")

    def test_sessione_con_rilancio_fallito(self):
        office = self.server.office
        office.sessions["rf"] = {"session": "rf", "status": "chiusa", "last": 0, "models": {}}
        try:
            with mock.patch.object(visual_office.rilancio, "rilanciata_il", return_value=False), \
                    mock.patch.object(visual_office.rilancio, "rilancio_fallito", return_value=True):
                riassunti = office.summaries()
        finally:
            office.sessions.pop("rf")
        self.assertEqual([s["outcome"] for s in riassunti if s["session"] == "rf"], ["rilancio_fallito"])

    def test_flusso_sse_con_screenshot_hello_e_sessioni(self):
        office = self.server.office
        chiamate = itertools.count()

        def since(ultimo, timeout=0):
            n = next(chiamate)
            office.shots["nuovo"] = {"n": n}
            return [{"id": 100 + n, "session": "s1"}]

        scritture = []

        def scrivi(dati):
            scritture.append(dati.decode())
            if len(scritture) > 3:
                raise BrokenPipeError
        gestore = self.handler.__new__(self.handler)
        gestore.send_response = gestore.send_header = gestore.end_headers = mock.Mock()
        gestore.headers = {"Host": "localhost"}
        gestore.wfile = mock.Mock(write=scrivi)
        versioni = itertools.chain(["v1"], itertools.repeat("v2"))
        with mock.patch.object(office, "since", since), \
                mock.patch.object(office, "summaries", return_value=[{"session": "s1", "status": "ok"}]), \
                mock.patch.object(visual_office, "elenco_pagina", side_effect=lambda s, e: s), \
                mock.patch.object(visual_office, "page_version", side_effect=lambda t: next(versioni)):
            gestore.stream()
        testo = "".join(scritture)
        for evento in ("event: screenshot", "event: hello", "event: all_sessions", "event: sessions"):
            self.assertIn(evento, testo)
        office.shots.pop("nuovo", None)


class AvvioTest(unittest.TestCase):
    def test_serve_con_watch_avvia_il_filo(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(visual_office.threading, "Thread") as filo:
            server = visual_office.serve(port=0, runs_dir=Path(tmp), watch=True)
            server.server_close()
        filo.return_value.start.assert_called_once()

    def test_blocco_main_chiama_main(self):
        sorgente = Path(visual_office.__file__)
        righe = sorgente.read_text().splitlines()
        n = next(i for i in range(len(righe), 0, -1) if righe[i - 1].startswith('if __name__ == "__main__"'))
        chiamato = mock.Mock()
        codice = compile("\n" * (n - 1) + 'if __name__ == "__main__":\n    main()\n', str(sorgente), "exec")
        exec(codice, {"__name__": "__main__", "main": chiamato})
        chiamato.assert_called_once()
