"""Il «clicca a caso» (O16): un robot tocca tutto, scrive cose assurde e dice quale gesto ha rotto la pagina."""
import contextlib
import io
import json
import runpy
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tools import render_check as rc

PULSANTE = """<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width"></head><body>
<h1>Prova</h1><button type="button" onclick="{azione}">Salva</button>
<button type="button" onclick="this.textContent='Fatto'">Altro</button><input type="number"><input type="text">
<select><option>uno</option><option>due</option></select><input type="checkbox"></body></html>"""


def vera():
    """Il browser vero di Playwright, se c'è (nella copia pubblica non è installato)."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            rc.apri_browser(p).close()
        return True
    except Exception:  # noqa: BLE001 - senza browser le prove vere si saltano
        return False


class Finto:
    """Un browser finto: gira ovunque e fa da pagina, contesto e browser insieme."""

    def __init__(self, controlli=None, guasti=None, al_gesto=None):
        self.controlli = controlli if controlli is not None else [{"tipo": "button", "nome": "Salva"}]
        self.guasti = guasti or []
        self.al_gesto = al_gesto
        self.ascolti, self.fatti = {}, []
        self.url = ""
        self.keyboard = types.SimpleNamespace(press=lambda tasto: self.fatti.append(("tasto", tasto)))

    def new_context(self, **opzioni):
        self.opzioni = opzioni
        return self

    def new_page(self):
        return self

    def route(self, _schema, gestore):
        self.gestore = gestore

    def route_web_socket(self, _schema, gestore):
        gestore(types.SimpleNamespace(close=lambda: None))

    def on(self, evento, gestore):
        self.ascolti[evento] = gestore

    def goto(self, url, **_k):
        self.url = url

    def wait_for_timeout(self, _ms):
        pass

    def evaluate(self, script, _arg=None):
        if script == rc.ELENCO_SCRIPT:
            return self.controlli
        return self.guasti.pop(0) if self.guasti else []

    def locator(self, _selettore):
        return self

    def nth(self, numero):
        self.scelto = numero
        return self

    def _agisci(self, *cosa):
        self.fatti.append(cosa)
        if self.al_gesto:
            self.al_gesto(self)

    def click(self, **_k):
        self._agisci("click", self.scelto)

    def fill(self, valore, **_k):
        self._agisci("fill", valore)

    def select_option(self, index=0, **_k):
        self._agisci("select", index)

    def close(self):
        pass


def playwright_finto(finto, errore=None):
    def lancia(**_k):
        if errore:
            raise errore
        return finto

    @contextlib.contextmanager
    def sync_playwright():
        yield types.SimpleNamespace(chromium=types.SimpleNamespace(launch=lancia))
    modulo = types.ModuleType("playwright.sync_api")
    modulo.sync_playwright = sync_playwright
    return mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": modulo})


def prova(finto, **k):
    k.setdefault("gesti", 5)
    with playwright_finto(finto):
        return rc.clic_a_caso("http://127.0.0.1:1/", **k)


class Richiesta:
    def __init__(self, url, metodo="GET", navigazione=False):
        self.url, self.method, self.navigazione = url, metodo, navigazione

    def is_navigation_request(self):
        return self.navigazione


class Rotta:
    def __init__(self, *a):
        self.request, self.esito = Richiesta(*a), None

    def continue_(self):
        self.esito = "passa"

    def abort(self):
        self.esito = "fermata"

    def fulfill(self, **k):
        self.esito = k


class ConBrowserFinto(unittest.TestCase):
    def test_sano_verde_con_riga_e_seme(self):
        esito = prova(Finto(), seme=7)
        self.assertTrue(esito["ok"])
        self.assertEqual(esito["riga"], "Clic a caso: 5 gesti, 0 errori (seme 7)")

    def test_rosso_dice_gesto_e_seme(self):
        def rompi(f):
            f.ascolti["pageerror"]("boom")
        esito = prova(Finto(al_gesto=rompi), seme=3)
        self.assertFalse(esito["ok"])
        for pezzo in ("gesto 1", "Salva", "boom", "seme 3"):
            self.assertIn(pezzo, esito["errori"][0])

    def test_stesso_seme_stessi_gesti(self):
        controlli = [{"tipo": t, "nome": t} for t in ("button", "number", "text", "select", "checkbox", "a")]
        a = prova(Finto(list(controlli)), seme=11, gesti=40)
        b = prova(Finto(list(controlli)), seme=11, gesti=40)
        c = prova(Finto(list(controlli)), seme=12, gesti=40)
        self.assertEqual(a["storia"], b["storia"])
        self.assertNotEqual(a["storia"], c["storia"])

    def test_messaggi_di_console(self):
        def scrivi(tipo, testo, url):
            return types.SimpleNamespace(type=tipo, text=testo, location={"url": url})

        def rompi(f):
            f.ascolti["console"](scrivi("log", "tutto bene", "http://127.0.0.1:1/a.js"))
            f.ascolti["console"](scrivi("error", "Failed to load resource: fermata", "https://example.com/x.png"))
            f.ascolti["console"](scrivi("error", "guasto vero", "http://127.0.0.1:1/a.js"))
        errori = prova(Finto(al_gesto=rompi), gesti=2)["errori"]
        self.assertEqual(len(errori), 1)  # lo stesso guasto si scrive una volta
        self.assertIn("guasto vero", errori[0])

    def test_risposta_di_errore_finestre_e_nuove_schede(self):
        chiusi, accettati = [], []

        def rompi(f):
            f.ascolti["response"](types.SimpleNamespace(status=500, url="http://127.0.0.1:1/api/x"))
            f.ascolti["response"](types.SimpleNamespace(status=500, url="https://example.com/"))
            f.ascolti["response"](types.SimpleNamespace(status=200, url="http://127.0.0.1:1/"))
            f.ascolti["dialog"](types.SimpleNamespace(accept=lambda: accettati.append(1)))
            f.ascolti["popup"](types.SimpleNamespace(close=lambda: chiusi.append(1)))
        esito = prova(Finto(al_gesto=rompi), gesti=1)
        self.assertEqual(len(esito["errori"]), 1)
        self.assertIn("500", esito["errori"][0])
        self.assertEqual((accettati, chiusi), ([1], [1]))

    def test_guasti_visti_nella_pagina(self):
        esito = prova(Finto(guasti=[["la pagina è bianca"]]), gesti=1)
        self.assertIn("apertura", esito["errori"][0])

    def test_le_richieste_non_escono_e_i_comandi_sono_finti(self):
        rotte = [Rotta("http://127.0.0.1:1/api/state"), Rotta("http://127.0.0.1:1/api/rilancia", "POST"),
                 Rotta("https://example.com/a.js"), Rotta("https://example.com/", "GET", True),
                 Rotta("data:text/plain,ciao")]

        def usa(f):
            for r in rotte:
                f.gestore(r)
        esito = prova(Finto(al_gesto=usa), gesti=1)
        self.assertEqual(rotte[0].esito, "passa")
        self.assertTrue(json.loads(rotte[1].esito["body"])["ok"])
        self.assertEqual(rotte[2].esito, "fermata")
        self.assertEqual(rotte[3].esito, {"status": 204})
        self.assertEqual(rotte[4].esito, "passa")
        self.assertEqual((esito["comandi_finti"], esito["richieste_fermate"]), (1, 2))

    def test_gesto_impossibile_si_salta(self):
        def rifiuta(_f):
            raise ValueError("coperto")
        esito = prova(Finto(al_gesto=rifiuta), gesti=2)
        self.assertTrue(esito["ok"])
        self.assertIn("non riuscito", esito["storia"][0])

    def test_nessun_controllo_si_ferma(self):
        esito = prova(Finto([]))
        self.assertEqual((esito["gesti"], esito["ok"]), (0, True))

    def test_tempo_massimo(self):
        ore = iter([0.0, 1.0, 99.0])
        esito = prova(Finto(), gesti=50, secondi=10, orologio=lambda: next(ore))
        self.assertEqual(esito["gesti"], 1)

    def test_senza_browser_non_provato(self):
        with playwright_finto(Finto(), errore=RuntimeError("manca")):
            esito = rc.clic_a_caso("http://127.0.0.1:1/")
        self.assertIsNone(esito["ok"])
        self.assertIn("NON PROVATO", esito["riga"])
        with mock.patch.dict(sys.modules, {"playwright.sync_api": None}):
            self.assertIsNone(rc.clic_a_caso("http://127.0.0.1:1/")["ok"])

    def test_il_browser_del_mac_o_quello_scelto(self):
        visti = []
        p = types.SimpleNamespace(chromium=types.SimpleNamespace(launch=lambda **k: visti.append(k)))
        with mock.patch.dict("os.environ", {"CLIC_CHROME": "/x/chrome"}):
            rc.apri_browser(p)
        with mock.patch.dict("os.environ", {"CLIC_CHROME": ""}), mock.patch.object(rc, "CHROME", __file__):
            rc.apri_browser(p)
        with mock.patch.dict("os.environ", {"CLIC_CHROME": ""}), mock.patch.object(rc, "CHROME", "/non/c-e"):
            rc.apri_browser(p)
        self.assertEqual([v.get("executable_path") for v in visti], ["/x/chrome", __file__, None])


class Comando(unittest.TestCase):
    def lancia(self, argomenti, ok=True):
        esito = {"ok": ok, "riga": "Clic a caso: prova", "errori": ["guasto"] if ok is False else []}
        with mock.patch.object(rc, "clic_a_caso", return_value=esito) as finto, \
                mock.patch("sys.stdout", new_callable=io.StringIO) as uscita:
            codice = rc.main(argomenti)
        return codice, uscita.getvalue(), finto

    def test_codici_di_uscita(self):
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text("<p>ciao</p>")
            for ok, codice in ((True, 0), (False, 1), (None, 3)):
                self.assertEqual(self.lancia(["clic", str(pagina), "--seme", "4"], ok)[0], codice)
            _, testo, finto = self.lancia(["clic", str(pagina), "--seme", "4"], False)
            self.assertIn("guasto", testo)
            self.assertEqual(finto.call_args.args[0], pagina.resolve().as_uri())
            self.assertEqual(finto.call_args.kwargs["seme"], 4)

    def test_lanciato_da_riga_di_comando(self):
        with mock.patch("sys.argv", ["render_check", "--help"]), mock.patch("sys.stdout", io.StringIO()), \
                mock.patch.dict(sys.modules):
            sys.modules.pop("tools.render_check")
            with self.assertRaises(SystemExit) as fine:
                runpy.run_module("tools.render_check", run_name="__main__")
        self.assertEqual(fine.exception.code, 0)

    def test_un_comando_scappato_non_arriva_alla_casa(self):
        with mock.patch("tools.rilancio.rilancia", side_effect=AssertionError("comando vero")) as vero, \
                rc.ufficio_finto() as indirizzo:
            richiesta = urllib.request.Request(indirizzo + "api/rilancia", data=b'{"session": "Demo-20261222-110000"}',
                                               headers={"X-Ufficio": "1"}, method="POST")
            with urllib.request.urlopen(richiesta, timeout=5) as r:
                self.assertIn("Prova", json.loads(r.read())["testo"])
        vero.assert_not_called()

    def test_ufficio_con_dati_finti(self):
        visti = {}

        def guarda(indirizzo, **_k):
            for rotta in ("api/sessions", "api/git", "api/pr-aperte", "api/claude", "api/pubblicazione"):
                with urllib.request.urlopen(indirizzo + rotta, timeout=5) as r:
                    visti[rotta] = json.loads(r.read())
            return {"ok": True, "riga": "Clic a caso: prova", "errori": []}
        with mock.patch.object(rc, "clic_a_caso", side_effect=guarda), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(rc.main(["clic", "--ufficio"]), 0)
        self.assertEqual(len(visti["api/sessions"]), 2)
        self.assertEqual(visti["api/pr-aperte"], [])


class Esterno(BaseHTTPRequestHandler):
    colpi: list = []

    def do_GET(self):
        self.colpi.append(self.path)
        self.send_response(204)
        self.end_headers()

    do_POST = do_GET

    def log_message(self, *_a):
        pass


@unittest.skipUnless(vera(), "manca il browser di Playwright")
class ConBrowserVero(unittest.TestCase):
    def prova_pagina(self, azione, **k):
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text(PULSANTE.format(azione=azione), encoding="utf-8")
            return rc.clic_a_caso(pagina.as_uri(), seme=5, gesti=25, **k)

    def test_pulsante_rotto_rosso_e_sano_verde(self):
        rotto = self.prova_pagina("throw new Error('rotto apposta')")
        self.assertFalse(rotto["ok"])
        self.assertIn("rotto apposta", rotto["errori"][0])
        self.assertIn("Salva", rotto["errori"][0])
        sano = self.prova_pagina("this.blur()")
        self.assertTrue(sano["ok"], sano["errori"])
        self.assertEqual(sano["storia"], self.prova_pagina("this.blur()")["storia"])

    def test_niente_esce_verso_la_rete(self):
        Esterno.colpi = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), Esterno)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            esito = self.prova_pagina(f"fetch('http://localhost:{server.server_address[1]}/fuori').catch(()=>0)")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(Esterno.colpi, [])
        self.assertGreater(esito["richieste_fermate"], 0)

    def test_computer_lento_stessa_storia(self):
        # ogni tocco risponde dopo quasi un secondo, come su un Mac carico: il gesto è fatto, non «non riuscito»
        lenta = ("this.blur()", "<script>addEventListener('pointerdown',()=>{const f=performance.now()+900;"
                                "while(performance.now()<f){}},true)</script>")
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text(PULSANTE.format(azione=lenta[0]) + lenta[1], encoding="utf-8")
            esito = rc.clic_a_caso(pagina.as_uri(), seme=5, gesti=8)
        self.assertEqual([g for g in esito["storia"] if "non riuscito" in g], [])
        self.assertEqual(len(esito["storia"]), 8)

    def test_niente_scappa_alla_chiusura_della_pagina(self):
        # un messaggio mandato mentre la pagina si ricarica salta i controlli sulle richieste
        Esterno.colpi = []
        fuori = ThreadingHTTPServer(("127.0.0.1", 0), Esterno)
        threading.Thread(target=fuori.serve_forever, daemon=True).start()
        altro = f"http://127.0.0.1:{fuori.server_address[1]}"
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1><button onclick="'
                  f"onpagehide=()=>{{navigator.sendBeacon('{altro}/a','x');"
                  f"fetch('{altro}/b',{{method:'POST',keepalive:true,mode:'no-cors',body:'x'}})}};"
                  'location.reload()">Vai</button>').encode()

        class Casa(Esterno):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(pagina)))
                self.end_headers()
                self.wfile.write(pagina)
        casa = ThreadingHTTPServer(("127.0.0.1", 0), Casa)
        threading.Thread(target=casa.serve_forever, daemon=True).start()
        try:
            esito = rc.clic_a_caso(f"http://127.0.0.1:{casa.server_address[1]}/", seme=2, gesti=4)
            time.sleep(0.5)
        finally:
            for server in (casa, fuori):
                server.shutdown()
                server.server_close()
        self.assertGreater(esito["gesti"], 0)
        self.assertEqual(Esterno.colpi, [])

    def test_testo_fuori_dallo_schermo(self):
        esito = self.prova_pagina("document.querySelector('h1').style.cssText='white-space:nowrap;margin-left:370px'")
        self.assertIn("esce dallo schermo", " ".join(esito["errori"]))


if __name__ == "__main__":
    unittest.main()
