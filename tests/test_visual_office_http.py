"""Prove delle rotte HTTP dell'ufficio virtuale su un server vero, su una porta libera."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tools import visual_office


class Ufficio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        sessione = cls.runs / "sess-1"
        (sessione / "llm").mkdir(parents=True)
        (sessione / "llm" / "p1.json").write_text('{"ok": true}')
        (sessione / "rapporto.md").write_text("ciao dal file")
        (sessione / "dati.zip").write_bytes(b"\x00\x01")
        (sessione / "rapporto-img.png").write_bytes(b"\x89PNG")
        visual_office.append_event(cls.runs, {"session": "sess-1", "phase": "start", "node": "Developer_Agent",
                                              "text": "avvio", "ts": 1})
        cls.server = visual_office.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, percorso, intestazioni=None):
        richiesta = urllib.request.Request(self.base + percorso, headers=intestazioni or {})
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, risposta.read(), dict(risposta.headers)
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.read(), dict(err.headers)

    def post(self, percorso, corpo, ufficio=True):
        dati = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        intestazioni = {"Content-Type": "application/json", **({"X-Ufficio": "1"} if ufficio else {})}
        richiesta = urllib.request.Request(self.base + percorso, data=dati, method="POST", headers=intestazioni)
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, json.loads(risposta.read() or b"{}")
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read() or b"{}")

    def test_pagine_non_eseguono_codice_in_linea_e_non_si_incorniciano(self):
        """B89: niente 'unsafe-inline' negli script, la pagina non va dentro un riquadro di un altro sito."""
        for percorso in ("/", "/index.html", "/git", "/api/sessions"):
            with self.subTest(percorso=percorso):
                stato, _, intestazioni = self.get(percorso)
                self.assertEqual(stato, 200)
                csp = intestazioni.get("Content-Security-Policy", "")
                script = next((p.strip() for p in csp.split(";") if p.strip().startswith("script-src")), "")
                self.assertEqual(script, "script-src 'self'")
                self.assertIn("frame-ancestors 'none'", csp)
                self.assertEqual(intestazioni.get("X-Frame-Options"), "DENY")

    def test_rotta_sconosciuta(self):
        self.assertEqual(self.get("/api/non-esiste")[0], 404)
        self.assertEqual(self.post("/api/non-esiste", {})[0], 404)

    def test_elenchi(self):
        for percorso in ("/api/claude", "/api/pubblicazione", "/api/campaigns", "/api/orders?session=sess-1",
                         "/api/fila?session=sess-1", "/api/files?session=sess-1", "/api/session?session=sess-1"):
            with self.subTest(percorso), mock.patch.object(visual_office.claude_al_lavoro, "sessions", return_value=[]), \
                    mock.patch.object(visual_office.claude_al_lavoro, "publishing", return_value=[]):
                self.assertEqual(self.get(percorso)[0], 200)

    def test_log_scaricabile(self):
        stato, corpo, testa = self.get("/api/log?session=sess-1&format=txt")
        self.assertEqual(stato, 200)
        self.assertIn("attachment", testa["Content-Disposition"])
        self.assertTrue(corpo)
        self.assertEqual(self.get("/api/log?session=sess-1")[0], 200)
        self.assertEqual(self.get("/api/log?session=../x")[0], 404)

    def test_file_di_sessione(self):
        stato, corpo, testa = self.get("/api/file?session=sess-1&path=rapporto.md")
        self.assertEqual((stato, corpo), (200, b"ciao dal file"))
        self.assertTrue(testa["Content-Type"].startswith("text/plain"))
        stato, _, testa = self.get("/api/file?session=sess-1&path=rapporto.md&download=1")
        self.assertIn("attachment", testa["Content-Disposition"])
        stato, corpo, testa = self.get("/api/file?session=sess-1&path=rapporto-img.png")
        self.assertEqual(stato, 200)
        self.assertEqual(testa["Content-Type"], "image/png")
        self.assertIn("attachment", self.get("/api/file?session=sess-1&path=dati.zip")[2]["Content-Disposition"])
        self.assertEqual(self.get("/api/file?session=sess-1&path=../../etc/passwd")[0], 404)

    def test_prompt_salvato(self):
        self.assertEqual(self.get("/api/prompt?session=sess-1&name=p1.json")[1], b'{"ok": true}')
        self.assertEqual(self.get("/api/prompt?session=sess-1&name=../p1.json")[0], 404)
        self.assertEqual(self.get("/api/prompt?session=sess-1&name=manca.json")[0], 404)

    def test_evento_intero(self):
        self.assertEqual(self.get("/api/event?id=abc&session=sess-1")[0], 404)
        self.assertEqual(self.get("/api/screenshot/latest?session=nessuna")[0], 404)

    def test_errore_pagina(self):
        self.assertEqual(self.post("/api/errore-pagina", {"messaggio": "boom", "file": "a.js", "riga": 3})[0], 200)
        registro = (self.runs / "errori-pagina.log").read_text()
        self.assertIn("boom", registro)
        self.assertEqual(self.post("/api/errore-pagina", {"messaggio": "x"}, ufficio=False)[0], 400)
        self.assertEqual(self.post("/api/errore-pagina", b"non json")[0], 400)
        self.assertEqual(self.post("/api/errore-pagina", [1, 2])[0], 400)

    def test_rilancia_richieste_non_valide(self):
        self.assertEqual(self.post("/api/rilancia", {"session": "sess-1"}, ufficio=False)[0], 400)
        self.assertEqual(self.post("/api/rilancia", {"session": "../x"})[0], 400)
        self.assertEqual(self.post("/api/rilancia", b"rotto")[0], 400)

    def test_rilancia_con_esito(self):
        with mock.patch.object(visual_office.rilancio, "rilancia", return_value={"ok": False, "testo": "no"}):
            self.assertEqual(self.post("/api/rilancia", {"session": "sess-1"})[0], 409)
        with mock.patch.object(visual_office.rilancio, "rilancia", return_value={"ok": True, "testo": "partita"}):
            self.assertEqual(self.post("/api/rilancia", {"session": "sess-1"})[0], 200)

    def test_in_testa_alla_fila(self):
        with mock.patch.object(visual_office.fila_casa, "in_testa_da_richiesta", return_value=(200, {"ok": True})) as testa:
            self.assertEqual(self.post("/api/fila/in-testa", {"ordine": "x"}), (200, {"ok": True}))
        testa.assert_called_once()

    def test_evento_non_valido(self):
        self.assertEqual(self.post("/api/event", {"nodo": "x"})[0], 400)
        self.assertEqual(self.post("/api/event", b"rotto")[0], 400)


class FunzioniTest(unittest.TestCase):
    def test_notifica_mac_non_solleva(self):
        with mock.patch("tools.sistema.nome", return_value="mac"), mock.patch("tools.sistema.ha", return_value=True):
            with mock.patch.object(visual_office.subprocess, "Popen") as apri:
                visual_office.mac_notify("Titolo", "testo")
            self.assertEqual(apri.call_args[0][0][0], "osascript")  # solo-mac: ok (ramo del Mac finto)
            with mock.patch.object(visual_office.subprocess, "Popen", side_effect=OSError):
                visual_office.mac_notify("T", "t")

    def test_ufficio_risponde(self):
        self.assertFalse(visual_office.office_answers(0))
        self.assertFalse(visual_office.office_answers(70000))
        self.assertFalse(visual_office.office_answers("abc"))
        with mock.patch.object(visual_office.urllib.request, "urlopen"):
            self.assertTrue(visual_office.office_answers(3002))
        with mock.patch.object(visual_office.urllib.request, "urlopen", side_effect=OSError):
            self.assertFalse(visual_office.office_answers(3002))


if __name__ == "__main__":
    unittest.main()
