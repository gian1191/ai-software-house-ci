"""Il «clicca a caso» (O16): un robot tocca tutto, scrive cose assurde e dice quale gesto ha rotto la pagina."""
import contextlib
import inspect
import io
import json
import runpy
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tools import render_check as rc

PULSANTE = """<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width"></head><body>
<h1>Prova</h1><button type="button" onclick="{azione}">Salva</button>
<button type="button" onclick="this.textContent='Fatto'">Altro</button><input type="number"><input type="text">
<select><option>uno</option><option>due</option></select><input type="checkbox"></body></html>"""


class Finto:
    """Un browser finto: gira ovunque e fa da pagina, contesto e browser insieme."""

    def __init__(self, controlli=None, guasti=None, al_gesto=None, toccabile=True):
        self.toccabile, self.frames = toccabile, [self]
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

    def add_init_script(self, script):
        self.avvio = script

    def route_web_socket(self, _schema, gestore):
        gestore(types.SimpleNamespace())  # la presa non si chiude: con Playwright 1.64 il robot si bloccava

    def on(self, evento, gestore):
        self.ascolti[evento] = gestore

    def goto(self, url, **_k):
        self.url = url

    def wait_for_timeout(self, _ms):
        pass

    def evaluate(self, script, _arg=None):
        if script == rc.ELENCO_SCRIPT:
            return self.controlli
        if script == rc.GUASTI_SCRIPT:
            return self.guasti.pop(0) if self.guasti else []
        if script == rc.TOCCABILE_SCRIPT:
            return self.toccabile
        return None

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

    def abort(self, motivo="failed"):
        self.esito = f"fermata: {motivo}"

    def fulfill(self, **k):
        self.esito = k


class ConBrowserFinto(unittest.TestCase):
    def test_sano_verde_con_riga_e_seme(self):
        esito = prova(Finto(), seme=7)
        self.assertTrue(esito["ok"])
        self.assertEqual(esito["riga"], "Clic a caso: 5 gesti, 0 errori (seme 7), gesti diversi 2 su 5")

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
        esito = prova(Finto(guasti=[["un testo esce dallo schermo"]]), gesti=1)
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
        self.assertEqual(rotte[2].esito, "fermata: failed")
        self.assertEqual(rotte[3].esito, "fermata: aborted")
        self.assertEqual(rotte[4].esito, "passa")
        self.assertEqual((esito["comandi_finti"], esito["richieste_fermate"]), (1, 2))

    def test_gesto_impossibile_si_salta(self):
        def rifiuta(_f):
            raise ValueError("coperto")
        esito = prova(Finto(al_gesto=rifiuta), gesti=2)
        self.assertTrue(esito["ok"])
        self.assertIn("non riuscito", esito["storia"][0])

    def test_coperto_o_bloccato_si_passa_oltre_senza_aspettare(self):
        for tipo in ("button", "number", "select"):
            finto = Finto([{"tipo": tipo, "nome": "x"}], toccabile=False)
            esito = prova(finto, gesti=1, seme=2)
            self.assertIn("non riuscito", esito["storia"][0])
            self.assertEqual(finto.fatti, [])

    def test_se_ogni_tocco_va_a_vuoto_non_e_mai_verde(self):
        coperta = prova(Finto(toccabile=False), gesti=12)
        self.assertEqual(coperta["gesti"], 12)
        self.assertIn("nessun pulsante si lascia toccare", " ".join(coperta["errori"]))
        self.assertTrue(prova(Finto(toccabile=False), gesti=rc.TOCCHI_A_VUOTO - 1)["ok"])  # troppo pochi per dirlo
        self.assertTrue(prova(Finto(), gesti=12)["ok"])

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


class ToccaDiPiu(unittest.TestCase):
    def test_va_a_cercare_i_comandi_mai_toccati(self):
        controlli = [{"tipo": "button", "nome": str(n), "posto": n} for n in range(30)]
        finto = Finto(controlli)
        prova(finto, gesti=40, seme=1)
        # scegliendo solo a caso, 40 gesti su 30 comandi ne toccherebbero circa 22
        self.assertGreaterEqual(len({f[1] for f in finto.fatti if f[0] == "click"}), 27)

    def test_pagine_in_piu_e_gesti_diversi(self):
        visti = []

        class Sito(Finto):
            def goto(self, url, **_k):
                visti.append(url)

        def rompi(f):
            f.ascolti["pageerror"]("boom in più" if visti[-1].endswith("/git") else "boom")
        esito = prova(Sito(al_gesto=rompi), gesti=10, altre=("/git",))
        self.assertEqual(visti, ["http://127.0.0.1:1/", "http://127.0.0.1:1/git"])
        self.assertEqual(esito["gesti"], 12)  # un quinto in più per la seconda pagina
        self.assertIn(f"gesti diversi {esito['diversi']} su 12", esito["riga"])
        self.assertIn("boom in più", " ".join(esito["errori"]))

    def test_i_rilanci_finti_si_contano(self):
        rotte = [Rotta("http://127.0.0.1:1/api/rilancia", "POST"), Rotta("http://127.0.0.1:1/api/altro", "POST")]

        def usa(f):
            for r in rotte:
                f.gestore(r)
        esito = prova(Finto(al_gesto=usa), gesti=1)
        self.assertEqual((esito["comandi_finti"], esito["rilanci_finti"]), (2, 1))

    def test_nascosta_solo_un_attimo_non_e_un_guasto(self):
        self.assertTrue(prova(Finto(guasti=[[rc.NASCOSTA]]), gesti=1)["ok"])
        self.assertTrue(prova(Finto(guasti=[[rc.BIANCA]] * 3), gesti=1)["ok"])  # una pagina che compare con calma
        finto = Finto(guasti=[[rc.NASCOSTA]] * 6)
        ancora = prova(finto, gesti=1)
        self.assertIn(rc.NASCOSTA, ancora["errori"][0])
        self.assertEqual(finto.guasti, [])  # quattro sguardi, poi lo sa già e non aspetta più


class OrologioEAttese(unittest.TestCase):
    """L'orologio della pagina va avanti solo fra un gesto e l'altro, e prima si aspettano le risposte."""

    def pagina(self, fili=(), rotta=False):
        stati, fatti = iter(fili), []

        def evaluate(script, valore=None):
            if rotta:
                raise RuntimeError("la pagina sta cambiando")
            fatti.append((script, valore))
            return next(stati, None) if script == rc.FILI_SCRIPT else None
        finta = types.SimpleNamespace(evaluate=evaluate, wait_for_timeout=lambda _ms: None)
        finta.frames = [finta]
        return finta, fatti

    def guardati(self, fatti):
        return sum(script == rc.FILI_SCRIPT for script, _ in fatti)

    def test_ogni_gesto_fa_passare_lo_stesso_tempo(self):
        pagina, fatti = self.pagina()
        rc._Guardiano("http://127.0.0.1:1/").calma(pagina)
        self.assertIn(rc.PASSO_OROLOGIO, [valore for _, valore in fatti])
        self.assertEqual(self.guardati(fatti), 2)  # senza risposte attese basta uno sguardo prima e uno dopo

    def test_un_riquadro_non_ancora_caricato_non_si_aspetta(self):
        pagina, _ = self.pagina()
        pigro, pronto = mock.Mock(url=""), mock.Mock(url="about:srcdoc")
        pagina.frames += [pigro, pronto]
        rc._Guardiano("http://127.0.0.1:1/").calma(pagina)
        pigro.evaluate.assert_not_called()  # non risponderebbe mai
        pronto.evaluate.assert_called_once()

    def test_il_filo_si_aspetta_finche_non_tace(self):
        # aperto e muto, poi due notizie, poi niente di nuovo
        pagina, fatti = self.pagina([(1, 1, 0), (1, 0, 1), (1, 0, 2)] + [(1, 0, 2)] * 20)
        guardiano = rc._Guardiano("http://127.0.0.1:1/")
        guardiano._rete_ferma(pagina)
        self.assertEqual((self.guardati(fatti), guardiano.fili), (7, (1, 2)))
        guardiano._rete_ferma(pagina)  # niente di nuovo dall'ultima volta: un solo sguardo
        self.assertEqual(self.guardati(fatti), 8)

    def test_si_aspetta_la_risposta_ma_non_il_filo_sempre_aperto(self):
        pagina, fatti = self.pagina()
        guardiano = rc._Guardiano("http://127.0.0.1:1/")
        guardiano.partita(types.SimpleNamespace(resource_type="eventsource"))
        self.assertEqual(guardiano.in_volo, set())
        lenta = mock.Mock(resource_type="fetch")
        guardiano.partita(lenta)
        pagina.wait_for_timeout = lambda _ms: self.guardati(fatti) == 3 and guardiano.in_volo.discard(lenta)
        guardiano._rete_ferma(pagina)
        self.assertEqual(self.guardati(fatti), 4)

    def test_una_risposta_che_non_arriva_mai_non_ferma_il_robot(self):
        pagina, fatti = self.pagina()
        guardiano = rc._Guardiano("http://127.0.0.1:1/")
        guardiano.in_volo.add("mai")
        guardiano._rete_ferma(pagina)
        self.assertEqual((self.guardati(fatti), guardiano.in_volo), (rc.GIRI_DI_ATTESA, set()))

    def test_gli_ascolti_sono_funzioni_che_playwright_1_64_accetta(self):
        finto = Finto()
        guardiano = rc._Guardiano("http://127.0.0.1:1/")
        guardiano.collega(finto, finto)
        # con un metodo di serie («set.discard») Playwright 1.64 si ferma e il giro non parte
        self.assertEqual([nome for nome, f in finto.ascolti.items() if inspect.isbuiltin(f)], [])
        for fine in ("requestfinished", "requestfailed"):
            guardiano.in_volo.add(fine)
            finto.ascolti[fine](fine)
        self.assertEqual(guardiano.in_volo, set())

    def test_pagina_che_non_risponde_un_momento_non_e_un_guasto(self):
        pagina, _ = self.pagina(rotta=True)
        rc._Guardiano("http://127.0.0.1:1/").calma(pagina)

    def test_nella_casa_finta_il_filo_non_aspetta_cinque_secondi(self):
        with mock.patch.object(rc.time, "sleep") as dorme:
            self.assertEqual(rc._niente_di_nuovo(0, timeout=5.0), [])
        dorme.assert_called_once_with(0.05)


class CartellaDeiBrowser(unittest.TestCase):
    def test_la_cartella_di_playwright_e_nient_altro(self):
        with tempfile.TemporaryDirectory() as d:
            programma = Path(d) / "browser" / "chromium-1" / "chrome-linux" / "chrome"
            finto = types.SimpleNamespace(executable_path=str(programma))
            with playwright_finto(finto):
                sys.modules["playwright.sync_api"].sync_playwright = lambda: contextlib.nullcontext(types.SimpleNamespace(chromium=finto))
                self.assertIsNone(rc.cartella_dei_browser())
                programma.parent.mkdir(parents=True)
                programma.touch()
                self.assertEqual(rc.cartella_dei_browser(), Path(d) / "browser")


class ServerDellaPagina(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        fuori = Path(cartella.name) / "segreto.txt"
        fuori.write_text("fuori")
        self.sito = Path(cartella.name) / "sito"
        for dentro in ("", "vuota", "con", "trappola"):
            (self.sito / dentro).mkdir(exist_ok=True)
        (self.sito / "la pagina.html").write_text("<p>ciao</p>")
        (self.sito / "dati.json").write_text("{}")
        (self.sito / "giro.mjs").write_text("export default 1")
        (self.sito / ".env").write_text("CHIAVE=1")
        (self.sito / "con" / "index.html").write_text("<p>dentro</p>")
        (self.sito / "trappola" / "index.html").symlink_to(fuori)
        (self.sito / "scorciatoia").symlink_to(fuori)
        (self.sito / "vestita").symlink_to(self.sito / ".env")

    def chiedi(self, indirizzo, **k):
        try:
            with urllib.request.urlopen(urllib.request.Request(indirizzo, **k), timeout=5) as r:
                return r.status, r.headers.get_content_type()
        except urllib.error.HTTPError as errore:
            return errore.code, ""

    def test_da_i_file_della_cartella_e_basta(self):
        with rc.pagina_servita(self.sito / "la pagina.html") as pagina:
            casa = pagina.rsplit("/", 1)[0]
            self.assertEqual(self.chiedi(pagina), (200, "text/html"))
            self.assertEqual(self.chiedi(f"{casa}/dati.json"), (200, "application/json"))
            self.assertEqual(self.chiedi(f"{casa}/giro.mjs"), (200, "text/javascript"))
            self.assertEqual(self.chiedi(f"{casa}/con/")[0], 200)
            self.assertEqual(self.chiedi(f"{casa}/favicon.ico")[0], 204)
            for vietato in (".env", "vestita", "scorciatoia", "trappola/", "vuota/", "manca.js", "%2e%2e/segreto.txt"):
                self.assertEqual(self.chiedi(f"{casa}/{vietato}")[0], 404, vietato)
            self.assertEqual(self.chiedi(pagina, headers={"Host": "altro.example"})[0], 403)
            self.assertEqual(self.chiedi(pagina, data=b"x", method="POST")[0], 204)
        with self.assertRaises(OSError):
            urllib.request.urlopen(pagina, timeout=2)  # finita la prova il server è spento


    def test_una_pagina_piu_in_basso_usa_i_file_sopra_di_lei(self):
        with rc.pagina_servita(self.sito / "con" / "index.html", self.sito) as pagina:
            self.assertTrue(pagina.endswith("/con/index.html"))
            self.assertEqual(self.chiedi(pagina)[0], 200)
            self.assertEqual(self.chiedi(pagina.replace("con/index.html", "dati.json"))[0], 200)
            self.assertEqual(self.chiedi(pagina.replace("con/index.html", ".env"))[0], 404)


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
            self.assertRegex(finto.call_args.args[0], r"^http://127\.0\.0\.1:\d+/index\.html$")
            self.assertEqual(finto.call_args.kwargs["seme"], 4)
            self.assertEqual(finto.call_args.kwargs["altre"], ())

    def test_la_cartella_del_sito(self):
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "pagine" / "index.html"
            pagina.parent.mkdir()
            pagina.write_text("<p>ciao</p>")
            _, _, finto = self.lancia(["clic", str(pagina), "--radice", d])
            self.assertRegex(finto.call_args.args[0], r"/pagine/index\.html$")
            codice, testo, finto = self.lancia(["clic", str(pagina), "--radice", str(pagina.parent / "altra")])
        self.assertEqual(codice, 3)
        self.assertIn("non sta nella cartella del sito", testo)
        finto.assert_not_called()

    def test_pagina_che_non_c_e_non_provato(self):
        codice, testo, finto = self.lancia(["clic", "/non/c-e/index.html"])
        self.assertEqual(codice, 3)
        self.assertIn("NON PROVATO", testo)
        finto.assert_not_called()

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

    def test_nella_casa_finta_l_elenco_arriva_subito_sul_filo(self):
        with mock.patch.object(rc, "_niente_di_nuovo", return_value=[]) as subito, rc.ufficio_finto() as indirizzo, \
                urllib.request.urlopen(indirizzo + "api/events", timeout=30) as filo:
            while not filo.readline().startswith(b"event: all_sessions"):
                pass
        subito.assert_called()

    def test_ufficio_con_dati_finti(self):
        visti = {}

        def guarda(indirizzo, **k):
            visti["altre"] = k["altre"]
            for rotta in ("api/sessions", "api/git", "api/pr-aperte", "api/claude", "api/pubblicazione"):
                with urllib.request.urlopen(indirizzo + rotta, timeout=5) as r:
                    visti[rotta] = json.loads(r.read())
            return {"ok": True, "riga": "Clic a caso: prova", "errori": []}
        with mock.patch.object(rc, "clic_a_caso", side_effect=guarda), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(rc.main(["clic", "--ufficio"]), 0)
        stati = {s["session"][-6:]: s["status"] for s in visti["api/sessions"]}
        self.assertEqual((stati["120000"], stati["130000"]), ("ferma?", "errore"))  # qui compare «Rilancia»
        self.assertEqual(len(visti["api/git"]["aperte"]), 1)
        self.assertEqual(visti["api/pr-aperte"], [])
        self.assertEqual(visti["altre"], ("/git",))


class Esterno(BaseHTTPRequestHandler):
    colpi: list = []

    def do_GET(self):
        self.colpi.append(self.path)
        self.send_response(204)
        self.end_headers()

    do_POST = do_GET

    def log_message(self, *_a):
        pass


def insieme(*lavori):
    """I lavori nello stesso momento, ognuno con il suo browser: sul Mac queste prove una alla volta erano troppo lunghe."""
    with ThreadPoolExecutor(4) as posti:
        return [fatto.result() for fatto in [posti.submit(lavoro) for lavoro in lavori]]


class Computer(threading.local):
    """Quante volte è rallentato il computer, per il solo lavoro che lo chiede."""

    volte = 1


def rallenta(computer, collega=rc._Guardiano.collega):
    """Il robot di sempre, su un computer più lento."""
    def piano(guardiano, contesto, pagina):
        collega(guardiano, contesto, pagina)
        contesto.new_cdp_session(pagina).send("Emulation.setCPUThrottlingRate", {"rate": computer.volte})
    return mock.patch.object(rc._Guardiano, "collega", piano)


@unittest.skipUnless(rc.c_e_un_browser(), rc.MANCA_BROWSER)
class ConBrowserVero(unittest.TestCase):
    def prova_pagina(self, azione, **k):
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text(PULSANTE.format(azione=azione), encoding="utf-8")
            return rc.clic_a_caso(pagina.as_uri(), seme=5, gesti=12, **k)

    def test_pulsante_rotto_rosso_e_sano_verde(self):
        rotto, sano, ancora = insieme(*(partial(self.prova_pagina, azione) for azione in (
            "throw new Error('rotto apposta')", "this.blur()", "this.blur()")))
        self.assertFalse(rotto["ok"])
        self.assertIn("rotto apposta", rotto["errori"][0])
        self.assertIn("Salva", rotto["errori"][0])
        self.assertTrue(sano["ok"], sano["errori"])
        self.assertEqual(sano["storia"], ancora["storia"])

    def test_pagine_di_un_giro_solo(self):
        """Se una è rossa, il suo nome è nell'errore."""
        insieme(self.quello_che_si_tocca_davvero_non_passa_per_coperto,
                self.computer_lento_stessa_storia,
                self.dati_chiesti_fuori_che_rompono_la_pagina_sono_un_errore,
                self.un_collegamento_verso_fuori_non_blocca_i_tocchi_dopo,
                self.testo_fuori_dallo_schermo,
                self.un_tocco_che_nasconde_tutto_e_rosso,
                self.un_velo_trasparente_su_tutto_e_rosso)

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

    def veloce_e_lento(self, prova, lento=4):
        """Gli esiti dello stesso giro su un computer normale e su uno rallentato `lento` volte."""
        computer = Computer()

        def giro(volte):
            computer.volte = volte
            return prova()
        with rallenta(computer):
            esiti = insieme(lambda: giro(1), lambda: giro(lento))
        self.assertEqual(esiti[0]["storia"], esiti[1]["storia"])
        return esiti

    def test_pulsanti_che_cambiano_con_l_orologio_stessa_storia(self):
        # ogni 0,3 secondi compare un pulsante e ne sparisce un altro: senza fermare l'orologio la storia cambia
        cambia = ('<script>let n=0;setInterval(()=>{n++;const v=document.getElementById("via");'
                  'v.hidden=!v.hidden;v.textContent="Gira "+n%7},300);'
                  'setTimeout(function ancora(){const t=document.getElementById("tardi");'
                  't.hidden=!t.hidden;setTimeout(ancora,700)},700)</script>')
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text(PULSANTE.format(azione="this.blur()") +
                              '<button id="via">Via</button><button id="tardi" hidden>Tardi</button>' + cambia,
                              encoding="utf-8")
            for esito in self.veloce_e_lento(lambda: rc.clic_a_caso(pagina.as_uri(), seme=1, gesti=15)):
                self.assertTrue(esito["ok"], esito["errori"])

    def test_ufficio_stessa_storia_anche_lento_e_rilancia_solo_per_finta(self):
        # con il seme 2 «Rilanciata ✓» cambiava a seconda della velocità
        with mock.patch("tools.rilancio.rilancia", side_effect=AssertionError("comando vero")) as vero, rc.ufficio_finto() as indirizzo:
            esiti = self.veloce_e_lento(lambda: rc.clic_a_caso(indirizzo, seme=2, gesti=20, altre=("/git",)))
        vero.assert_not_called()
        for esito in esiti:
            self.assertTrue(esito["ok"], esito["errori"])
            self.assertGreater(esito["rilanci_finti"], 0)

    def dati_chiesti_fuori_che_rompono_la_pagina_sono_un_errore(self):
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1><script>'
                  "const r = new XMLHttpRequest(); r.open('GET', 'https://example.invalid/dati');"
                  "r.onerror = () => { throw new Error('rotta senza i dati') }; r.send();</script>")
        esito = self.prova_cartella(pagina, gesti=1)
        self.assertIn("rotta senza i dati", " ".join(esito["errori"]))

    def un_collegamento_verso_fuori_non_blocca_i_tocchi_dopo(self):
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / "index.html"
            pagina.write_text(PULSANTE.format(azione="this.blur()") + '<a href="https://example.invalid/x">Fuori</a>',
                              encoding="utf-8")
            esito = rc.clic_a_caso(pagina.as_uri(), seme=5, gesti=8)
        self.assertTrue(esito["ok"], esito["errori"])
        self.assertGreater(esito["richieste_fermate"], 0)
        # un valore che il campo non accetta può non riuscire: un tocco no
        self.assertEqual([g for g in esito["storia"] if g.startswith("tocco") and "non riuscito" in g], [])

    def computer_lento_stessa_storia(self):
        # ogni tocco risponde dopo più di mezzo secondo, come su un Mac carico: il gesto è fatto, non «non riuscito»
        lenta = ("this.blur()", "<script>addEventListener('pointerdown',()=>{const f=performance.now()+700;"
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

    def testo_fuori_dallo_schermo(self):
        esito = self.prova_pagina("document.querySelector('h1').style.cssText='white-space:nowrap;margin-left:370px'")
        self.assertIn("esce dallo schermo", " ".join(esito["errori"]))

    def prova_cartella(self, pagina, gesti=4, **file):
        with tempfile.TemporaryDirectory() as d:
            for nome, testo in {"index.html": pagina, **{n.replace("_", "."): t for n, t in file.items()}}.items():
                (Path(d) / nome).write_text(testo, encoding="utf-8")
            with rc.pagina_servita(Path(d) / "index.html") as indirizzo:
                return rc.clic_a_caso(indirizzo, seme=1, gesti=gesti)

    def test_pagina_di_due_file_verde_e_con_i_dati_rotti_rossa(self):
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>Lista</h1><p></p>'
                  '<script type="module" src="giro.js"></script>')
        giro = "const d = await (await fetch('dati.json')).json(); document.querySelector('p').textContent = d.nome;"
        sana, rotta = insieme(*(partial(self.prova_cartella, pagina, giro_js=giro, dati_json=dati)
                                for dati in ('{"nome": "pane"}', '{"nome": ')))
        self.assertTrue(sana["ok"], sana["errori"])
        self.assertFalse(rotta["ok"])
        self.assertIn("JSON", rotta["errori"][0])

    def un_velo_trasparente_su_tutto_e_rosso(self):
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1><button>Uno</button><button>Due</button>'
                  '<div style="position:fixed;inset:0"></div>')
        self.assertIn("nessun pulsante si lascia toccare", " ".join(self.prova_cartella(pagina, gesti=12)["errori"]))

    def un_tocco_che_nasconde_tutto_e_rosso(self):
        testa = '<!DOCTYPE html><meta name="viewport" content="width=device-width">'
        nascondi = "document.body.style.display='none'"
        # un giro intero del robot: tocca, la pagina sparisce, lui lo dice
        esito = self.prova_cartella(f'{testa}<h1>x</h1><button onclick="{nascondi}">Via</button>', gesti=1)
        self.assertIn(rc.NASCOSTA, " ".join(esito["errori"]))

    def test_che_cosa_vede_lo_sguardo(self):
        """Tutti i modi di sparire, e le pagine sane che ci somigliano: basta lo sguardo del robot, con un browser solo."""
        from playwright.sync_api import sync_playwright
        testa = '<!DOCTYPE html><meta name="viewport" content="width=device-width">'
        velo = "const v=document.createElement('div');v.style.cssText='position:fixed;inset:0;background:{}';document.body.append(v)"
        sparite = ("document.body.style.display='none'", "document.documentElement.style.opacity=0",
                   "document.body.style.visibility='hidden'", "document.querySelector('main').hidden=true",
                   "document.querySelector('main').style.cssText='height:0;overflow:hidden'",
                   "document.querySelector('main').style.cssText='position:absolute;left:-9999px'",
                   "document.querySelector('main').style.cssText='position:absolute;top:-9999px'",
                   "document.body.style.overflowX='hidden';document.querySelector('main').style.transform='translateX(100vw)'",
                   velo.format("#fff"))
        sane = ("<div style='position:fixed;inset:0;background:#dde'></div><form style='position:fixed;left:30%;top:30%;width:15%;height:15%'>"
                "<input style='width:90%'></form>",  # uno sfondo pieno, e davanti un riquadro piccolo fra un punto e l'altro dello sguardo
                "<div style='display:contents'>solo testo</div>",
                "<div style='height:0;overflow:hidden'><p style='position:absolute'>esce dal contenitore</p></div>",
                "<div style='height:0;overflow:hidden'><p style='position:fixed;top:0'>fisso</p></div>",
                "<p>sotto</p><div style='position:fixed;inset:0;background:#fff'><h2>una finestra piena</h2></div>",
                "<p>sotto</p><div style='position:fixed;inset:0;background:rgba(0,0,0,.5)'></div>",
                "<p>sotto</p><div style='position:fixed;inset:0;opacity:.2'><i style='position:fixed;inset:0;background:#fff'></i></div>",
                "<p>sotto</p><div style='position:fixed;inset:0;background:#fff;clip-path:inset(0 0 50% 0)'></div>")
        with sync_playwright() as p:
            browser = rc.apri_browser(p)
            pagina = browser.new_page()
            for azione in sparite:
                pagina.set_content(f"{testa}<main><h1>x</h1><button>Via</button></main>")
                self.assertEqual(pagina.evaluate(rc.GUASTI_SCRIPT), [], azione)
                pagina.evaluate(f"() => {{ {azione} }}")
                self.assertRegex(" ".join(pagina.evaluate(rc.GUASTI_SCRIPT)), "nascosta|bianca", azione)
            for corpo in sane:
                pagina.set_content(testa + corpo)
                self.assertEqual(pagina.evaluate(rc.GUASTI_SCRIPT), [], corpo)
            browser.close()

    def test_pagina_quasi_tutta_coperta_fa_tutti_i_gesti_e_trova_il_rotto(self):
        coperti = "".join(f"<button>Coperto {n}</button>" for n in range(20))
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1>'
                  f'<div style="position:relative">{coperti}<input readonly><select></select><button aria-disabled="true">Fermo</button>'
                  '<div style="position:absolute;inset:0;z-index:2"></div></div>'
                  '<button onclick="throw new Error(\'rotto apposta\')">Rotto</button>')
        from playwright.sync_api import Locator
        chiesti = []  # su chi il robot chiede davvero un gesto al browser: lì, se è coperto, aspetterebbe a vuoto

        def spia(vero):
            def gesto(locator, *a, **k):
                chiesti.append(str(locator))
                return vero(locator, *a, **k)
            return gesto

        with contextlib.ExitStack() as spie:
            for nome in ("click", "fill", "select_option"):
                spie.enter_context(mock.patch.object(Locator, nome, spia(getattr(Locator, nome))))
            for esito in self.veloce_e_lento(lambda: self.prova_cartella(pagina, gesti=40), lento=6):
                self.assertEqual(esito["gesti"], 40)
                self.assertIn("rotto apposta", " ".join(esito["errori"]))
        self.assertTrue(chiesti)
        # i primi 23 comandi (da 0 a 22) sono coperti o bloccati: si saltano subito. Resta solo l'ultimo, il rotto
        self.assertEqual([c for c in chiesti if "nth=23" not in c], [])

    def quello_che_si_tocca_davvero_non_passa_per_coperto(self):
        pagina = ('<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1>'
                  # il primo sta sotto una striscia fissa finché non si scorre; il secondo sotto un velo che se ne va in mezzo secondo
                  '<div style="position:fixed;top:0;left:0;right:0;height:60px;background:#eee">Striscia</div>'
                  '<a href="#a">un collegamento <b>su più pezzi</b></a><label><input type="checkbox">Spunta</label>'
                  '<div style="height:1500px"></div><button>In fondo</button>'
                  '<style>@keyframes via{to{visibility:hidden}}#velo{position:fixed;inset:0;animation:via .5s forwards}</style>'
                  '<script>addEventListener("click",()=>{const v=document.createElement("div");v.id="velo";'
                  'document.getElementById("velo")?.remove();document.body.append(v)})</script>')
        esito = self.prova_cartella(pagina, gesti=6)
        self.assertEqual([g for g in esito["storia"] if "non riuscito" in g], [])
        self.assertTrue(esito["ok"], esito["errori"])

    def test_gli_errori_che_arrivano_tardi_sono_rossi(self):
        testa = '<!DOCTYPE html><meta name="viewport" content="width=device-width"><h1>x</h1>'
        dopo = "const da=performance.now();(function giro(){{if(performance.now()-da>{}) throw new Error('tardi');requestAnimationFrame(giro)}})()"
        casi = {"dopo l'ultimo gesto": f'<button onclick="{dopo.format(700)}">Via</button>',
                "senza gesti": f"<script>{dopo.format(900)}</script>",
                "timer scritto a parole": "<script>setTimeout(\"throw new Error('tardi')\", 300)</script>",
                "timer in un riquadro": "<iframe srcdoc=\"<p>y</p><script>setTimeout(()=>{throw new Error('tardi')},300)</script>\"></iframe>"}
        esiti = insieme(*(partial(self.prova_cartella, testa + corpo, gesti=1) for corpo in casi.values()))
        for caso, esito in zip(casi, esiti, strict=True):
            with self.subTest(caso):
                self.assertIn("tardi", " ".join(esito["errori"]))

    def test_dissolvenze_riquadri_e_collegamenti_sempre_aperti_non_sono_guasti(self):
        testa = '<!DOCTYPE html><meta name="viewport" content="width=device-width">'
        casi = {"fra due schermate": '<main><h1>x</h1><button onclick="const m=document.querySelector(\'main\');'
                                     "m.animate([{opacity:0},{opacity:0}],900)\">Via</button></main>",
                "compare con calma": "<main><h1>x</h1></main><script>document.querySelector('main').animate([{opacity:0},{opacity:0}],1900)</script>",
                "riquadri pigri": '<h1>x</h1><button>Via</button><iframe loading="lazy" hidden src="https://example.invalid/"></iframe>'
                                  '<div style="height:9000px"></div><iframe loading="lazy" src="https://example.invalid/"></iframe>',
                "riquadro senza programmi": '<h1>x</h1><iframe sandbox srcdoc="<p>y</p>"></iframe><iframe src="https://example.invalid/"></iframe>',
                "presa sempre aperta": '<h1>x</h1><script>new WebSocket("wss://example.invalid/filo")</script><button>Via</button>'}
        esiti = insieme(*(partial(self.prova_cartella, testa + corpo, gesti=2) for corpo in casi.values()))
        for caso, esito in zip(casi, esiti, strict=True):
            with self.subTest(caso):
                self.assertTrue(esito["ok"], esito["errori"] or esito["riga"])


if __name__ == "__main__":
    unittest.main()
