"""O07: dove l'iPhone finto non c'è, la pagina si guarda nel browser e il risultato lo dice."""
import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from tools import qa_tools as qa
from tools import render_check, workspace
from tools import telefono_di_prova as tel

PAGINA = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>x</title>
<body style="margin:0"><h1>Pizzeria Da Ugo</h1><p>Prenota <b>un tavolo</b></p><button disabled>Avanti</button>
<input placeholder="Il tuo nome"><input type=password value=segreta><p style="display:none">nascosto</p>
<a href="#x"><span>Chiama</span></a><div id=js></div><p style="margin-top:1200px">Orari di apertura</p>
<script>document.getElementById('js').textContent='largo '+innerWidth+' rtc '+typeof RTCPeerConnection</script>"""


def png(larghezza=780, altezza=1688):
    buf = io.BytesIO()
    Image.new("RGB", (larghezza, altezza), (255, 255, 255)).save(buf, "PNG")
    return buf.getvalue()


class QualeTest(unittest.TestCase):
    def test_solo_il_mac_con_un_iphone_scelto_usa_il_simulatore(self):
        con = {"IOS_SIMULATOR_UDID": "abc"}
        self.assertEqual(tel.quale("mac", con), "simulatore")
        for sistema, ambiente in (("mac", {}), ("mac", {"IOS_SIMULATOR_UDID": ""}), ("linux", {}), ("linux", con), ("altro", con)):
            self.assertEqual(tel.quale(sistema, ambiente), "browser", (sistema, ambiente))


class PaginaFinta:
    """Una pagina di Playwright finta: ricorda che cosa le hanno chiesto."""

    def __init__(self, risposta):
        self.risposta, self.chieste, self.aperti = risposta, [], []
        self.lanciati, self.esito = [], {"valore": "pronto"}  # lo script di preparazione e che cosa risponde

    def goto(self, url, **_k):
        self.aperti.append(url)
        return self.risposta

    def wait_for_timeout(self, _millisecondi):
        """Finta: non aspetta."""

    def wait_for_function(self, script, timeout):
        self.chieste.append((script, timeout))
        elementi = [{"tipo": "Button", "testo": "Avanti", "x": 10, "y": 20, "spento": True},
                    {"tipo": "StaticText", "testo": "Orari", "x": 5, "y": 1300, "spento": False}]
        if "__prepara" in script:
            if isinstance(self.esito, Exception):
                raise self.esito
            return SimpleNamespace(json_value=lambda: self.esito)
        valore = elementi if "querySelectorAll" in script else "schermata"
        return SimpleNamespace(json_value=lambda: {"valore": valore})

    def evaluate(self, script):
        self.lanciati.append(script)

    def screenshot(self, **_k):
        return png()


class BrowserFintoTest(unittest.TestCase):
    """Con un Playwright finto: gira anche dove il browser manca (nel giro pubblico)."""

    def setUp(self):
        self.pagina = PaginaFinta(SimpleNamespace(ok=True, status=200))
        self.lanci, self.strade, self.contesti, self.chiusi = [], [], [], []
        self.webkit = "/non/c-e"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def _browser(self, nome):
        contesto = SimpleNamespace(add_init_script=lambda _s: None, new_page=lambda: self.pagina,
                                   route=lambda quali, che_fare: self.strade.append((quali, che_fare)))

        def nuovo(**opzioni):
            self.contesti.append(opzioni)
            return contesto

        def lancia(**opzioni):
            self.lanci.append((nome, opzioni))
            return SimpleNamespace(new_context=nuovo, close=lambda: self.chiusi.append(nome),
                                   browser_type=SimpleNamespace(name=nome))
        return lancia

    @contextlib.contextmanager
    def finto(self):
        @contextlib.contextmanager
        def sync_playwright():
            yield SimpleNamespace(chromium=SimpleNamespace(launch=self._browser("chromium")),
                                  webkit=SimpleNamespace(executable_path=self.webkit, launch=self._browser("webkit")))
        modulo = SimpleNamespace(sync_playwright=sync_playwright)
        with mock.patch.dict(sys.modules, {"playwright": SimpleNamespace(), "playwright.sync_api": modulo}):
            yield

    def _screenshot(self, url="http://localhost:81/a.html"):
        scritto = io.StringIO()
        with self.finto(), contextlib.redirect_stdout(scritto):
            codice = tel.screenshot_browser(url, self.dir / "foto.png")
        return codice, scritto.getvalue()

    def test_foto_con_il_browser_che_c_e_chiuso_alla_rete(self):
        codice, scritto = self._screenshot()
        self.assertEqual(codice, 0)
        self.assertIn("provato nel browser, non sull'iPhone finto (motore chromium, 390 punti, 2 elementi", scritto)
        self.assertEqual((self.dir / "foto.png").read_bytes(), png())
        self.assertEqual(self.pagina.aperti, ["http://127.0.0.1:81/a.html"])
        self.assertIn("--proxy-bypass-list=<-loopback>;127.0.0.1:81", self.lanci[0][1]["args"])
        self.assertEqual(self.contesti[0]["viewport"], {"width": 390, "height": 844})
        self.assertEqual(self.contesti[0]["service_workers"], "block")  # non lavorano di nascosto dopo la chiusura
        self.assertEqual(self.chiusi, ["chromium"])
        self.assertTrue(all(limite == tel.ATTESA_PAGINA for _script, limite in self.pagina.chieste))

    def test_su_linux_webkit_se_e_installato(self):
        self.webkit = __file__
        codice, scritto = self._con_sistema("linux", {}, lambda: self._screenshot("http://127.0.0.1/a.html"))
        self.assertEqual((codice, self.lanci), (0, [("webkit", {"proxy": {"server": "http://127.0.0.1:9", "bypass": "127.0.0.1:80"}})]))
        self.assertIn("motore webkit", scritto)

    def test_sul_mac_mai_webkit_ma_il_browser_delle_altre_prove_chiuso_alla_rete(self):
        self.webkit = __file__
        codice, scritto = self._con_sistema("mac", {}, self._screenshot)
        self.assertEqual((codice, [nome for nome, _opzioni in self.lanci]), (0, ["chromium"]))
        self.assertIn("--proxy-server=http://127.0.0.1:9", self.lanci[0][1]["args"])
        self.assertIn("--proxy-bypass-list=<-loopback>;127.0.0.1:81", self.lanci[0][1]["args"])
        self.assertIn("motore chromium", scritto)

    def test_le_richieste_fuori_dalla_pagina_sono_fermate_e_contate(self):
        fermate = []

        def apri(_url, **_k):
            quali, che_fare = self.strade[0]
            for url in ("http://127.0.0.1:81/mia.png", "http://127.0.0.1:3002/", "https://esempio.invalid/f.jpg", "data:,x"):
                if quali(url):
                    che_fare(SimpleNamespace(request=SimpleNamespace(url=url), abort=lambda url=url: fermate.append(url)))
            return SimpleNamespace(ok=True, status=200)
        self.pagina.goto = apri
        self.assertIn("2 richieste a internet fermate", self._screenshot()[1])
        self.assertEqual(fermate, ["http://127.0.0.1:3002/", "https://esempio.invalid/f.jpg"])

    def test_non_provato_dice_perche(self):
        def rotto(*_a, **_k):
            raise RuntimeError("pagina bloccata\ndettagli lunghi")
        casi = [("https://127.0.0.1/a", None, "solo pagine di questo computer"),
                ("http://127.0.0.1:80@esempio.invalid/", None, "solo pagine di questo computer"),
                ("http://127.0.0.1:81/a", lambda *_a, **_k: SimpleNamespace(ok=False, status=404), "risposta 404"),
                ("http://127.0.0.1:81/a", lambda *_a, **_k: None, "risposta assente"),
                ("http://127.0.0.1:81/a", rotto, "RuntimeError: pagina bloccata\n")]
        for url, apri, atteso in casi:
            with self.subTest(atteso):
                self.pagina.goto = apri
                codice, scritto = self._screenshot(url)
                self.assertEqual(codice, 3)
                self.assertTrue(scritto.startswith("NON PROVATO: "), scritto)
                self.assertIn(atteso, scritto)
                self.assertFalse((self.dir / "foto.png").exists())

    def test_senza_playwright_tre_e_non_provato(self):
        scritto = io.StringIO()
        with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}), contextlib.redirect_stdout(scritto), \
                mock.patch.object(tempfile, "tempdir", str(self.dir)):
            self.assertEqual(tel.main(["http://127.0.0.1:81/a"]), 3)
        self.assertEqual(scritto.getvalue(), "NON PROVATO: manca Playwright\n")
        self.assertEqual(list(self.dir.iterdir()), [])  # niente cartelle vuote lasciate in giro

    def test_a_mano_la_foto_va_in_una_cartella_nuova_e_il_posto_non_si_sceglie(self):
        scritto = io.StringIO()
        with self.finto(), contextlib.redirect_stdout(scritto), mock.patch.object(tempfile, "tempdir", str(self.dir)):
            self.assertEqual(tel.main(["http://127.0.0.1:81/a"]), 0)
        foto = Path(scritto.getvalue().strip().split("La foto è in ")[1])
        self.assertEqual((foto.read_bytes(), foto.parent.parent), (png(), self.dir))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tel.main(["http://127.0.0.1:81/a", str(self.dir / "altrove.png")]), 2)
        self.assertFalse((self.dir / "altrove.png").exists())

    def test_uso_sbagliato(self):
        with contextlib.redirect_stderr(io.StringIO()) as scritto, mock.patch.object(sys, "argv", ["x"]):
            self.assertEqual(tel.main(), 2)
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(tel.__file__, run_name="__main__")
        self.assertEqual((uscita.exception.code, scritto.getvalue().count("Uso:")), (2, 2))

    # ---- il controllo della casa (qa_tools) su un computer senza iPhone finto

    def _controllo(self, sistema="linux", ambiente=None, **mobile):
        self.ctx = qa.ToolContext(project_path=self.dir, run_dir=self.dir / "sessione", mobile={
            "web_url": "http://127.0.0.1:81/a.html", "vision": False, "launch_wait_seconds": 0, **mobile})
        return self._con_sistema(sistema, ambiente or {}, lambda: qa.interactive_mobile_test(self.ctx, "guarda"))

    def _con_sistema(self, sistema, ambiente, cosa):
        with self.finto(), mock.patch.object(qa.sistema, "nome", return_value=sistema), mock.patch.object(qa, "_driver", None), \
                mock.patch.dict(qa.os.environ, {"IOS_SIMULATOR_UDID": "", **ambiente}):
            return cosa()

    def test_il_controllo_non_si_ferma_e_dice_con_cosa_ha_guardato(self):
        for sistema, ambiente in (("linux", {}), ("linux", {"IOS_SIMULATOR_UDID": "abc"}), ("mac", {})):
            with self.subTest(sistema=sistema, ambiente=ambiente):
                esito = self._controllo(sistema, ambiente)
                self.assertTrue(esito["ok"], esito)
                self.assertEqual((esito["telefono_di_prova"], esito["nota"], esito["motore"]),
                                 ("browser", "provato nel browser, non sull'iPhone finto", "chromium"))
                self.assertEqual(esito["elements"], ["Button 'Avanti' @ 10,20 (disabilitato)",
                                                     "StaticText 'Orari' @ 5,1300 (più in basso, fuori dalla foto)"])
                self.assertEqual(esito["screen_size_points"], {"width": 390, "height": 844})
                self.assertTrue(Path(esito["screenshot"]).is_file())
                self.assertNotIn("avviso", esito)
                self.assertNotIn("setup_result", esito)

    def test_script_di_preparazione_analisi_e_avviso(self):
        guarda = tel.guarda
        with mock.patch.object(qa, "call_vision_model", return_value="bella") as vision, \
                mock.patch.object(tel, "guarda", lambda *a, **k: {**guarda(*a, **k), "fermate": 3}):
            esito = self._controllo(setup_js="return 'x'", vision=True)
            saltato = self._con_sistema("linux", {}, lambda: qa.interactive_mobile_test(self.ctx, skip_setup=True))
        self.assertEqual((esito["setup_result"], esito["skipped_screen"], esito["analysis"]), ("pronto", "schermata", "bella"))
        self.assertIn("guarda", vision.call_args_list[0].args[0])
        self.assertIn("3 cose a internet", esito["avviso"])
        self.assertNotIn("setup_result", saltato)

    def test_lo_script_parte_una_volta_sola_anche_se_cambia_pagina(self):
        casi = [({"valore": "pronto"}, "pronto"), ({"valore": None}, None),
                (RuntimeError("Execution context was destroyed, most likely because of a navigation"), None)]
        for risposta, atteso in casi:
            with self.subTest(risposta):
                self.pagina.esito, self.pagina.lanciati = risposta, []
                esito = self._controllo(setup_js="document.querySelector('a').click()")
                self.assertTrue(esito["ok"], esito)
                self.assertEqual(esito["setup_result"], atteso)
                self.assertEqual(sum("querySelector('a').click()" in s for s in self.pagina.lanciati), 1)

    def test_uno_script_rotto_e_non_provato_con_il_perche(self):
        for risposta, atteso in (({"errore": "TypeError: manca"}, "mobile.setup_js si è fermato: TypeError: manca"),
                                 (RuntimeError("Timeout 30000ms exceeded."), "Timeout 30000ms exceeded.")):
            with self.subTest(atteso):
                self.pagina.esito = risposta
                esito = self._controllo(setup_js="rotto()")
                self.assertFalse(esito["ok"])
                self.assertIn("NON PROVATO", esito["error"])
                self.assertIn(atteso, esito["error"])

    def test_se_la_pagina_non_si_e_vista_la_richiesta_non_dice_iphone(self):
        frase = "✅ Approvati dal QA_Agent sul simulatore iPhone. "
        for mobile in ({"web_url": "https://esempio.invalid/"}, {"web_url": None, "bundle_id": "x"}):
            with self.subTest(mobile):
                self._controllo()  # il ciclo prima era andato bene: il suo foglio non deve restare
                self.assertFalse(self._controllo(**mobile)["ok"])
                self.assertEqual(qa._rapporto_visivo(self.ctx, frase), "✅ Approvati dal QA_Agent (NON PROVATO sul "
                                 "telefono: la pagina non si è potuta guardare). ")

    def test_un_app_per_iphone_nel_browser_non_si_prova(self):
        for mobile in ({"web_url": None, "bundle_id": "x"}, {"app_path": "/x.app"}):
            esito = self._controllo(**mobile)
            self.assertFalse(esito["ok"])
            self.assertIn("NON PROVATO: qui non c'è l'iPhone finto", esito["error"])

    def test_senza_browser_il_controllo_dice_non_provato(self):
        esito = self._controllo(web_url="https://esempio.invalid/")
        self.assertEqual((esito["ok"], esito["telefono_di_prova"]), (False, "browser"))
        self.assertIn("NON PROVATO", esito["error"])
        self.assertEqual((self.ctx.run_dir / qa.FOGLIO_TELEFONO).read_text(encoding="utf-8").strip(), qa.MAI_VISTA)

    def test_nel_browser_non_si_tocca(self):
        self._controllo()
        esito = self._con_sistema("linux", {}, lambda: qa.mobile_action_execute(self.ctx, "tap", x=1, y=2))
        self.assertEqual((esito["ok"], esito["telefono_di_prova"]), (False, "browser"))
        self.assertIn("NON PROVATO", esito["error"])

    def test_la_richiesta_di_unione_dice_browser_e_non_iphone_finto(self):
        frase = "✅ Approvati dal QA_Agent sul simulatore iPhone. "
        self.assertIn(frase, (Path(qa.__file__).parent.parent / "orchestrator.py").read_text(encoding="utf-8"))
        self._controllo()
        self.assertEqual(qa._rapporto_visivo(self.ctx, frase + "Bene"),
                         "✅ Approvati dal QA_Agent (provato nel browser, non sull'iPhone finto). Bene")
        self.assertIsNone(qa._rapporto_visivo(self.ctx, None))
        qa._segna_telefono(self.ctx, "simulatore")
        self.assertEqual(qa._rapporto_visivo(self.ctx, frase), frase)
        self.ctx.run_dir = None
        qa._segna_telefono(self.ctx, "browser")  # senza cartella della sessione non scrive niente
        self.assertEqual(qa._rapporto_visivo(self.ctx, frase), frase)


@unittest.skipUnless(render_check.c_e_un_browser(), render_check.MANCA_BROWSER)
class BrowserVeroTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def _guarda(self, pagina, secondi=0, **opzioni):
        (self.dir / "a.html").write_text(pagina, encoding="utf-8")
        server, porta = workspace.serve_directory(self.dir)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return tel.guarda(f"http://127.0.0.1:{porta}/a.html", attesa=secondi, **opzioni)

    def test_pagina_vera_a_390_punti(self):
        visto = self._guarda(PAGINA, prepara="document.querySelector('h1').textContent = 'Cambiata'; return 'fatto'")
        with Image.open(io.BytesIO(visto["foto"])) as foto:
            self.assertEqual(foto.size, (780, 1688))  # 390x844 punti, due pixel per punto
        self.assertIn("Pizzeria Da Ugo", visto["skipped_screen"])
        self.assertEqual((visto["setup_result"], visto["fermate"]), ("fatto", 0))
        testo = "\n".join(visto["elementi"])
        for atteso in ("StaticText 'Cambiata' @", "Button 'Avanti' @", "(disabilitato)", "TextField 'Il tuo nome' @",
                       "Link 'Chiama' @", "largo 390 rtc undefined", "'Orari di apertura' @"):
            self.assertIn(atteso, testo)
        self.assertIn(tel.FUORI_FOTO, testo)
        self.assertNotIn("nascosto", testo)
        self.assertNotIn("segreta", testo)

    def test_uno_script_che_cambia_pagina(self):
        (self.dir / "b.html").write_text("<!doctype html><p>Seconda pagina</p>", encoding="utf-8")
        pagina = "<!doctype html><a href='b.html'>Vai</a><form action='b.html'><button>Invia</button></form>"
        for script in ("document.querySelector('a').click()", "document.querySelector('form').submit()"):
            with self.subTest(script):
                visto = self._guarda(pagina, prepara=script, secondi=0.5)
                self.assertIn("Seconda pagina", visto["elementi"][0])
        visto = self._guarda("<!doctype html><p id=n></p><script>n.textContent = 'aperta ' + (sessionStorage.n = "
                             "Number(sessionStorage.n || 0) + 1) + ' volte'</script>", prepara="location.reload()", secondi=0.5)
        self.assertIn("aperta 2 volte", visto["elementi"][0])

    def test_pagina_larga_misure_riportate_allo_schermo(self):
        visto = self._guarda("<!doctype html><body style='margin:0'><button style='position:absolute;left:880px;width:100px'>Qui</button>")
        x = int(visto["elementi"][0].split("@ ")[1].split(",")[0])
        self.assertTrue(330 <= x <= 390, visto["elementi"])

    def test_una_pagina_che_chiama_fuori_e_contata_e_una_vietata_agli_script_si_legge(self):
        visto = self._guarda("<!doctype html><meta http-equiv=Content-Security-Policy content=\"script-src 'none'\">"
                             "<p>Ciao</p><img src=https://esempio.invalid/f.jpg>")
        self.assertEqual(visto["fermate"], 1)
        self.assertIn("Ciao", visto["elementi"][0])

    def test_una_pagina_bloccata_non_ferma_la_casa(self):
        with mock.patch.object(tel, "ATTESA_PAGINA", 1500), self.assertRaises(tel.NonProvato):
            self._guarda("<!doctype html><p>Ciao</p>", prepara="while (true) {}")


if __name__ == "__main__":
    unittest.main()
