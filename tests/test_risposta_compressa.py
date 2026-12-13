"""U06: le risposte dell'ufficio viaggiano schiacciate, e un file che non è cambiato non si riscarica.

Dal telefono ogni apertura riscaricava tutto «gonfio». Adesso i testi viaggiano con gzip (un terzo del peso)
e, se il telefono ha già la versione giusta, il Mac risponde solo «è uguale a prima» (stato 304).
"""
import gzip
import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from email.message import Message
from pathlib import Path

from tools import risposta_compressa, static_unico, visual_office

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
GZIP = {"Accept-Encoding": "gzip, deflate, br"}


def corpo_di_10_kb() -> bytes:
    """Un elenco come quelli che manda l'ufficio, lungo 10 KB giusti."""
    voci = [{"session": f"sessione-{n}", "status": "in corso", "task": f"ordine numero {n} della fila"} for n in range(400)]
    return json.dumps(voci, ensure_ascii=False).encode()[:10240]


def corpo_che_non_si_schiaccia(lunghezza: int = 2048) -> bytes:
    """Byte senza ripetizioni (sempre gli stessi a ogni giro): gzip non riesce a farli più piccoli."""
    pezzi, seme = [], b"ufficio"
    while sum(map(len, pezzi)) < lunghezza:
        seme = hashlib.sha256(seme).digest()
        pezzi.append(seme)
    return b"".join(pezzi)[:lunghezza]


class Prepara(unittest.TestCase):
    def test_corpo_di_10_kb_compresso_sotto_4_kb(self):
        originale = corpo_di_10_kb()
        self.assertEqual(len(originale), 10240)
        corpo, intestazioni = risposta_compressa.prepara(originale, GZIP)
        self.assertLess(len(corpo), 4096)
        self.assertEqual(gzip.decompress(corpo), originale)
        self.assertEqual(intestazioni["Content-Encoding"], "gzip")
        self.assertEqual(intestazioni["Content-Length"], str(len(corpo)))
        self.assertEqual(intestazioni["Vary"], "Accept-Encoding")

    def test_il_foglio_di_stile_vero_pesa_meno_della_meta(self):
        originale = (OFFICE / "office.css").read_bytes()
        corpo, _ = risposta_compressa.prepara(originale, GZIP)
        self.assertLess(len(corpo), len(originale) // 2)

    def test_senza_accept_encoding_nessuna_compressione(self):
        originale = corpo_di_10_kb()
        for richiesta in ({}, {"Accept-Encoding": "identity"}, {"Accept-Encoding": "br, deflate"},
                          {"Accept-Encoding": "gzip;q=0"}, {"Accept-Encoding": "gzip; q=0.0, br"},
                          {"Accept-Encoding": ""}):
            with self.subTest(richiesta=richiesta):
                corpo, intestazioni = risposta_compressa.prepara(originale, richiesta)
                self.assertEqual(corpo, originale)
                self.assertNotIn("Content-Encoding", intestazioni)
                self.assertEqual(intestazioni["Content-Length"], "10240")
                self.assertEqual(intestazioni["Vary"], "Accept-Encoding")

    def test_accept_encoding_si_legge_in_ogni_forma(self):
        originale = corpo_di_10_kb()
        for richiesta in ({"accept-encoding": "gzip"}, {"ACCEPT-ENCODING": "GZIP"}, {"Accept-Encoding": "br,gzip;q=0.5"},
                          {"Accept-Encoding": "gzip;q=sbagliato"}):
            with self.subTest(richiesta=richiesta):
                _, intestazioni = risposta_compressa.prepara(originale, richiesta)
                self.assertEqual(intestazioni.get("Content-Encoding"), "gzip")

    def test_legge_anche_le_intestazioni_vere_di_una_richiesta(self):
        richiesta = Message()
        richiesta["Accept-Encoding"] = "gzip"
        _, intestazioni = risposta_compressa.prepara(corpo_di_10_kb(), richiesta)
        self.assertEqual(intestazioni["Content-Encoding"], "gzip")

    def test_corpo_piccolo_non_compresso(self):
        for lunghezza in (0, 10, 1024):
            with self.subTest(lunghezza=lunghezza):
                originale = b"a" * lunghezza
                corpo, intestazioni = risposta_compressa.prepara(originale, GZIP)
                self.assertEqual(corpo, originale)
                self.assertNotIn("Content-Encoding", intestazioni)
        corpo, intestazioni = risposta_compressa.prepara(b"a" * 1025, GZIP)
        self.assertEqual(intestazioni["Content-Encoding"], "gzip")
        self.assertLess(len(corpo), 1025)

    def test_se_schiacciato_non_pesa_meno_resta_com_e(self):
        originale = corpo_che_non_si_schiaccia()
        corpo, intestazioni = risposta_compressa.prepara(originale, GZIP)
        self.assertEqual(corpo, originale)
        self.assertNotIn("Content-Encoding", intestazioni)

    def test_lo_stesso_corpo_schiacciato_due_volte_e_identico(self):
        originale = corpo_di_10_kb()
        prima_volta = risposta_compressa.prepara(originale, GZIP)[0]
        seconda_volta = risposta_compressa.prepara(originale, GZIP)[0]
        self.assertEqual(prima_volta, seconda_volta)
        self.assertNotEqual(prima_volta, originale)  # è davvero la versione schiacciata, non l'originale due volte

    def test_etag_viene_dal_contenuto(self):
        uno = risposta_compressa.prepara(b"ciao", {})[1]["ETag"]
        self.assertEqual(uno, f'"{static_unico.impronta(b"ciao")}"')
        self.assertEqual(risposta_compressa.prepara(b"ciao", {})[1]["ETag"], uno)
        self.assertNotEqual(risposta_compressa.prepara(b"ciao!", {})[1]["ETag"], uno)

    def test_etag_del_corpo_schiacciato_e_segnato_come_debole(self):
        originale = corpo_di_10_kb()
        intero = risposta_compressa.prepara(originale, {})[1]["ETag"]
        schiacciato = risposta_compressa.prepara(originale, GZIP)[1]["ETag"]
        self.assertEqual(schiacciato, "W/" + intero)

    def test_stesso_etag_da_304(self):
        originale = corpo_di_10_kb()
        for richiesta in ({}, GZIP):
            etag = risposta_compressa.prepara(originale, richiesta)[1]["ETag"]
            for chiesto in (etag, etag.removeprefix("W/"), "W/" + etag.removeprefix("W/"), f'"altra", {etag}'):
                with self.subTest(richiesta=richiesta, chiesto=chiesto):
                    corpo, intestazioni = risposta_compressa.prepara(originale, {**richiesta, "If-None-Match": chiesto})
                    self.assertIsNone(corpo, "corpo None vuol dire: rispondi 304, il browser ha già questa versione")
                    self.assertEqual(intestazioni["ETag"], etag)
                    self.assertNotIn("Content-Length", intestazioni)
                    self.assertNotIn("Content-Encoding", intestazioni)

    def test_etag_diverso_manda_il_corpo(self):
        originale = corpo_di_10_kb()
        for chiesto in ('"vecchia"', "", "senza-virgolette"):
            with self.subTest(chiesto=chiesto):
                corpo, _ = risposta_compressa.prepara(originale, {"If-None-Match": chiesto})
                self.assertEqual(corpo, originale)


class NelServer(unittest.TestCase):
    """Il server dell'ufficio usa `prepara` per le risposte JSON e per i file della pagina."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        for n in range(60):
            visual_office.append_event(cls.runs, {"session": f"sessione-{n}", "phase": "start", "node": "Developer_Agent",
                                                  "text": "avvio", "ts": 1})
        (cls.runs / "sessione-0" / "rapporto.md").write_text("riga del rapporto\n" * 500, encoding="utf-8")
        cls.server = visual_office.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.porta = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def chiedi(self, percorso, intestazioni=None, metodo="GET", corpo=None):
        """Una richiesta senza aiuti: quello che torna è proprio quello che ha viaggiato."""
        linea = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(linea.close)
        linea.request(metodo, percorso, body=corpo, headers=intestazioni or {})
        risposta = linea.getresponse()
        return risposta.status, risposta.read(), dict(risposta.getheaders())

    def test_i_file_della_pagina_viaggiano_schiacciati(self):
        for percorso, file in (("/static/office.css", "office.css"), ("/", "index.html"), ("/index.html", "index.html"),
                               ("/static/pacco_riprova.js", "pacco_riprova.js"), ("/static/traduttore.json", "traduttore.json")):
            with self.subTest(percorso=percorso):
                originale = (OFFICE / file).read_bytes()
                stato, corpo, intestazioni = self.chiedi(percorso, GZIP)
                self.assertEqual(stato, 200)
                self.assertEqual(intestazioni["Content-Encoding"], "gzip")
                self.assertEqual(intestazioni["Content-Length"], str(len(corpo)))
                self.assertLess(len(corpo), len(originale))
                self.assertEqual(gzip.decompress(corpo), originale)
                self.assertEqual(intestazioni["Vary"], "Accept-Encoding")
                self.assertEqual(intestazioni["X-Content-Type-Options"], "nosniff")
                self.assertIn("script-src 'self'", intestazioni["Content-Security-Policy"])

    def test_senza_accept_encoding_il_file_arriva_intero(self):
        stato, corpo, intestazioni = self.chiedi("/static/office.css")
        self.assertEqual(stato, 200)
        self.assertEqual(corpo, (OFFICE / "office.css").read_bytes())
        self.assertNotIn("Content-Encoding", intestazioni)
        self.assertTrue(intestazioni["Content-Type"].startswith("text/css"))

    def test_i_file_della_pagina_si_ricontrollano_ma_non_si_riscaricano(self):
        for richiesta in ({}, GZIP):
            with self.subTest(richiesta=richiesta):
                stato, _, intestazioni = self.chiedi("/static/office.css", richiesta)
                self.assertEqual(stato, 200)
                # «no-cache»: il telefono chiede sempre se è cambiato (pagina sempre aggiornata), ma non riscarica
                self.assertEqual(intestazioni["Cache-Control"], "no-cache")
                etag = intestazioni["ETag"]
                stato, corpo, intestazioni = self.chiedi("/static/office.css", {**richiesta, "If-None-Match": etag})
                self.assertEqual(stato, 304)
                self.assertEqual(corpo, b"")
                self.assertEqual(intestazioni["ETag"], etag)
                self.assertEqual(intestazioni["Cache-Control"], "no-cache")
                self.assertNotIn("Content-Encoding", intestazioni)
        stato, corpo, _ = self.chiedi("/static/office.css", {"If-None-Match": '"versione-vecchia"'})
        self.assertEqual(stato, 200)
        self.assertEqual(corpo, (OFFICE / "office.css").read_bytes())

    def test_dopo_un_304_la_stessa_linea_serve_ancora(self):
        linea = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(linea.close)
        linea.request("GET", "/static/office.css")
        risposta = linea.getresponse()
        risposta.read()
        linea.request("GET", "/static/office.css", headers={"If-None-Match": risposta.getheader("ETag")})
        seconda = linea.getresponse()
        self.assertEqual((seconda.status, seconda.read()), (304, b""))
        linea.request("GET", "/static/claude_sala.css")
        terza = linea.getresponse()
        self.assertEqual((terza.status, terza.read()), (200, (OFFICE / "claude_sala.css").read_bytes()))

    def test_le_risposte_json_grandi_viaggiano_schiacciate(self):
        stato, intero, intestazioni = self.chiedi("/api/sessions")
        self.assertEqual(stato, 200)
        self.assertGreater(len(intero), 1024)
        self.assertNotIn("Content-Encoding", intestazioni)
        stato, corpo, intestazioni = self.chiedi("/api/sessions", GZIP)
        self.assertEqual(stato, 200)
        self.assertEqual(intestazioni["Content-Encoding"], "gzip")
        self.assertLess(len(corpo), len(intero) // 2)
        self.assertEqual(len(json.loads(gzip.decompress(corpo))), 60)
        # i dati dell'ufficio cambiano di continuo: il telefono non li mette da parte
        self.assertEqual(intestazioni["Cache-Control"], "no-store")
        self.assertTrue(intestazioni["Content-Type"].startswith("text/plain"))

    def test_json_non_cambiato_risponde_304_solo_alle_letture_riuscite(self):
        stato, corpo, intestazioni = self.chiedi("/api/sessions")
        etag = intestazioni["ETag"]
        stato, corpo, _ = self.chiedi("/api/sessions", {"If-None-Match": etag})
        self.assertEqual((stato, corpo), (304, b""))
        # una risposta di errore non diventa mai «è uguale a prima»
        stato, corpo, intestazioni = self.chiedi("/api/non-esiste")
        self.assertEqual(stato, 404)
        stato, corpo, _ = self.chiedi("/api/non-esiste", {"If-None-Match": intestazioni["ETag"]})
        self.assertEqual(stato, 404)
        self.assertEqual(json.loads(corpo), {"error": "non trovato"})
        # e nemmeno la risposta a un comando (POST)
        stato, corpo, intestazioni = self.chiedi("/api/non-esiste", metodo="POST", corpo=b"{}")
        stato, corpo, _ = self.chiedi("/api/non-esiste", {"If-None-Match": intestazioni["ETag"]}, metodo="POST", corpo=b"{}")
        self.assertEqual(stato, 404)
        self.assertEqual(json.loads(corpo), {"error": "non trovato"})

    def test_il_pacco_dei_programmi_viaggia_schiacciato_con_la_stessa_impronta(self):
        pezzi = ["diagnosi.js", "office.js", "fila_casa.js"]
        percorso = "/static/tutto.js?p=" + ",".join(pezzi)
        originale = static_unico.unisci(OFFICE, pezzi)
        impronta = f'"{static_unico.impronta(originale)}"'
        stato, corpo, intestazioni = self.chiedi(percorso, GZIP)
        self.assertEqual(stato, 200)
        self.assertEqual(intestazioni["Content-Encoding"], "gzip")
        self.assertEqual(intestazioni["Content-Length"], str(len(corpo)))
        self.assertEqual(intestazioni["Vary"], "Accept-Encoding")
        self.assertLess(len(corpo), len(originale) // 2)
        self.assertEqual(gzip.decompress(corpo), originale)
        self.assertEqual(intestazioni["ETag"], "W/" + impronta)
        self.assertEqual(intestazioni["Cache-Control"], "no-cache")
        self.assertTrue(intestazioni["Content-Type"].startswith("text/javascript"))
        stato, corpo, intestazioni = self.chiedi(percorso, {**GZIP, "If-None-Match": intestazioni["ETag"]})
        self.assertEqual((stato, corpo), (304, b""))
        stato, corpo, intestazioni = self.chiedi(percorso)
        self.assertEqual((stato, corpo), (200, originale))
        self.assertEqual(intestazioni["ETag"], impronta)
        self.assertNotIn("Content-Encoding", intestazioni)

    def test_i_file_da_scaricare_e_la_diretta_restano_come_sono(self):
        for percorso in ("/api/file?session=sessione-0&path=rapporto.md", "/api/file?session=sessione-0&path=rapporto.md&download=1",
                         "/api/log?session=sessione-0"):
            with self.subTest(percorso=percorso):
                stato, _, intestazioni = self.chiedi(percorso, GZIP)
                self.assertEqual(stato, 200)
                self.assertNotIn("Content-Encoding", intestazioni)
                self.assertNotIn("ETag", intestazioni)
                self.assertEqual(intestazioni["Cache-Control"], "no-store")
        linea = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(linea.close)
        linea.request("GET", "/api/events", headers=GZIP)
        diretta = linea.getresponse()
        self.assertEqual(diretta.status, 200)
        self.assertEqual(diretta.getheader("Content-Type"), "text/event-stream")
        self.assertIsNone(diretta.getheader("Content-Encoding"))
        self.assertEqual(diretta.getheader("Cache-Control"), "no-store")
        self.assertTrue(diretta.fp.readline().startswith(b"event: hello"))


class AltriFileDellaPagina(unittest.TestCase):
    """Un file della pagina che non è testo (una figura) resta com'era: intero e mai messo da parte."""

    def test_una_figura_non_si_schiaccia_e_resta_no_store(self):
        with tempfile.TemporaryDirectory() as cartella:
            pagina = Path(cartella) / "pagina"
            pagina.mkdir()
            figura = b"\x89PNG" + b"\x00" * 4000
            (pagina / "figura.png").write_bytes(figura)
            office = visual_office.Office(Path(cartella) / "runs")
            server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, pagina))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            linea = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
            self.addCleanup(linea.close)
            linea.request("GET", "/static/figura.png", headers=GZIP)
            risposta = linea.getresponse()
            self.assertEqual((risposta.status, risposta.read()), (200, figura))
            self.assertEqual(risposta.getheader("Content-Type"), "image/png")
            self.assertEqual(risposta.getheader("Cache-Control"), "no-store")
            self.assertIsNone(risposta.getheader("Content-Encoding"))
            self.assertIsNone(risposta.getheader("ETag"))


if __name__ == "__main__":
    unittest.main()
