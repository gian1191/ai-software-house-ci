"""O19: le pagine si guardano con un browser vero anche dove il Chrome del Mac non c'è."""
import contextlib
import importlib
import io
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_render_check_finto import FakeTab
from tools import pronto_per
from tools import render_check as rc

SENZA_MAC = mock.patch.object(rc, "CHROME", "/non/esiste")


class TabConRete(FakeTab):
    """Una pagina finta che, aprendosi, chiede cose alla rete."""

    def __init__(self, richieste, **k):
        super().__init__(**k)
        self.richieste = richieste

    def on(self, _evento, funzione):
        self.funzione = funzione

    def goto(self, *_a, **_k):
        for url, tipo in self.richieste:
            self.funzione(SimpleNamespace(url=url, resource_type=tipo))


class BrowserDiPlaywrightTest(unittest.TestCase):
    """Chrome del Mac assente, browser di Playwright (finto) presente."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "index.html").write_text("<body><p>x</p></body>")
        ambiente = mock.patch.dict(os.environ, {"CLIC_CHROME": ""})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        SENZA_MAC.start()
        self.addCleanup(mock.patch.stopall)

    def _con(self, tab, presente=True):
        """Playwright finto: dice dove sta il suo programma e ricorda come è stato lanciato."""
        lanci = []
        programma = str(self.dir / "index.html") if presente else "/non/c-e"

        def lancia(**opzioni):
            lanci.append(opzioni)
            return SimpleNamespace(new_page=lambda **_k: tab, close=lambda: None)

        @contextlib.contextmanager
        def sync_playwright():
            yield SimpleNamespace(chromium=SimpleNamespace(executable_path=programma, launch=lancia))

        modulo = SimpleNamespace(sync_playwright=sync_playwright)
        finto = mock.patch.dict(sys.modules, {"playwright": SimpleNamespace(), "playwright.sync_api": modulo})

        @contextlib.contextmanager
        def con():
            with finto:
                yield lanci

        return con()

    def test_con_un_pezzo_dalla_rete_non_si_giudica_e_non_si_scrive(self):
        trovate = ["immagine rotta: mia.png", "le 3 schede non hanno tutte la loro foto"]
        tab = TabConRete([("https://esempio.invalid/foto.jpg", "image")], found=trovate, wide=True)
        with self._con(tab):
            problemi = rc.render_problems(self.dir)
            self.assertEqual(rc.repair_contrast(self.dir), 0)
            self.assertEqual(rc.repair_overflow(self.dir), 0)
        self.assertEqual(problemi, ["[desktop] immagine rotta: mia.png", "[telefono] immagine rotta: mia.png"])

    def test_i_caratteri_dalla_rete_e_i_file_locali_non_contano(self):
        tab = TabConRete([("https://esempio.invalid/a.woff2", "font"), ("file:///tmp/a.png", "image")],
                         found=["qualcosa"])
        with self._con(tab):
            self.assertIn("[desktop] qualcosa", rc.render_problems(self.dir))

    def test_il_browser_che_parte(self):
        with self._con(FakeTab()) as lanci:
            self.assertTrue(rc.c_e_un_browser())
        self.assertEqual(len(lanci), 1)

    def test_le_tre_funzioni_guardano_la_pagina(self):
        guasta = ["immagine rotta: foto.png"]
        with self._con(FakeTab(found=guasta)) as lanci:
            problemi = rc.render_problems(self.dir)
            rc.repair_contrast(self.dir)
            rc.repair_overflow(self.dir)
        self.assertIn("[desktop] immagine rotta: foto.png", problemi)
        self.assertEqual(len(lanci), 3)

    def test_il_browser_resta_chiuso_alla_rete(self):
        with self._con(FakeTab()) as lanci:
            rc.render_problems(self.dir)
        self.assertIn("--proxy-server=http://127.0.0.1:9", lanci[0]["args"])
        # WebRTC: il Chromium intero ascolta il primo nome, quello senza finestra il secondo
        for nome in ("--webrtc-ip-handling-policy", "--force-webrtc-ip-handling-policy"):
            self.assertIn(f"{nome}=disable_non_proxied_udp", lanci[0]["args"])
        self.assertNotIn("executable_path", lanci[0])

    def test_le_foto_dalla_rete_non_si_dicono_rotte(self):
        trovate = ["immagine rotta: https://images.unsplash.com/a", "immagine rotta: mia.png"]
        with self._con(FakeTab(found=trovate)):
            problemi = rc.render_problems(self.dir)
        self.assertNotIn("[desktop] " + trovate[0], problemi)
        self.assertIn("[desktop] " + trovate[1], problemi)

    def test_senza_nessun_browser_tornano_vuote(self):
        with self._con(FakeTab(found=["x"]), presente=False) as lanci:
            self.assertEqual(rc.render_problems(self.dir), [])
            self.assertEqual(rc.repair_contrast(self.dir), 0)
            self.assertEqual(rc.repair_overflow(self.dir), 0)
        self.assertEqual(lanci, [])

    def test_senza_playwright_non_c_e_browser(self):
        with mock.patch.dict(sys.modules, {"playwright.sync_api": None}):
            self.assertIsNone(rc.browser_vero())
            self.assertFalse(rc.c_e_un_browser())

    def test_browser_scelto_a_mano(self):
        with mock.patch.dict(os.environ, {"CLIC_CHROME": "/x/chrome"}):
            self.assertEqual(rc.browser_vero(), "/x/chrome")


class SaltiContatiTest(unittest.TestCase):
    """Gira sempre: senza browser le prove vere si saltano dicendolo, e qui si contano."""

    def test_senza_browser_si_salta_con_la_scritta(self):
        import tests.test_render_check as vere
        try:
            with mock.patch.object(rc, "c_e_un_browser", return_value=False):
                modulo = importlib.reload(vere)
            prove = unittest.defaultTestLoader.loadTestsFromModule(modulo)
            esito = unittest.TextTestRunner(stream=io.StringIO()).run(prove)
            self.assertGreaterEqual(prove.countTestCases(), 11)
            self.assertEqual({motivo for _, motivo in esito.skipped}, {rc.MANCA_BROWSER})
            self.assertEqual(len(esito.skipped), prove.countTestCases())  # nessuna gira, nessuna sparisce
        finally:
            importlib.reload(vere)


class ProntoPerTest(unittest.TestCase):
    def _righe(self, browser):
        uscita = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            pronto_per.main("linux", ha=lambda _n: True, ambiente={}, casa=Path(tmp), casa_utente=Path(tmp),
                            uscita=uscita, programmi=[], browser=browser)
        return uscita.getvalue()

    def test_dice_che_manca_il_browser(self):
        self.assertIn("Manca il browser per le prove delle pagine", self._righe(lambda: False))
        self.assertNotIn("Manca il browser", self._righe(lambda: True))


def _programma_vero():
    """Un browser vero, preso dalla strada chiusa alla rete (sul Mac: il suo Chrome scelto a mano)."""
    return os.getenv("CLIC_CHROME") or (rc.CHROME if Path(rc.CHROME).exists() else "")


@unittest.skipUnless(rc.c_e_un_browser(), rc.MANCA_BROWSER)
class ReteChiusaVeraTest(unittest.TestCase):
    """Browser vero chiuso alla rete: quello che non ha potuto vedere non si giudica e non si «ripara»."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        ambiente = mock.patch.dict(os.environ, {"CLIC_CHROME": _programma_vero()})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        if not os.environ["CLIC_CHROME"]:
            SENZA_MAC.start()
            self.addCleanup(SENZA_MAC.stop)

    def _pagina(self, corpo):
        testo = f"<!doctype html><html><body style='margin:0;background:#fff'>{corpo}</body></html>"
        (self.dir / "index.html").write_text(testo, encoding="utf-8")
        return testo

    def test_foto_dalla_rete_la_pagina_resta_com_e(self):
        ascolto = socket.socket()
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen()
        self.addCleanup(ascolto.close)
        foto = f"http://127.0.0.1:{ascolto.getsockname()[1]}/foto.jpg"
        testo = self._pagina(f"<section style='height:600px;background:url({foto}) center/cover;color:#fff'>"
                             "<h1>Trattoria Da Mario</h1><p>Cucina di casa dal 1980</p></section>"
                             "<div style='width:900px'>largo</div>")
        self.assertEqual(rc.render_problems(self.dir), [])
        self.assertEqual(rc.repair_contrast(self.dir), 0)
        self.assertEqual(rc.repair_overflow(self.dir), 0)
        self.assertEqual((self.dir / "index.html").read_text(encoding="utf-8"), testo)

    def test_senza_rete_di_mezzo_si_giudica_tutto(self):
        self._pagina("<p style='color:#fff'>Testo bianco su bianco</p>")
        self.assertTrue(any("contrasto" in p for p in rc.render_problems(self.dir)))

    def test_nessun_pacchetto_udp(self):
        try:
            prova = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(prova.close)
            prova.connect(("192.0.2.1", 1))  # non spedisce niente: dice solo l'indirizzo di questo computer
            ip = prova.getsockname()[0]
            ascolto = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(ascolto.close)
            ascolto.bind((ip, 0))
        except OSError:
            self.skipTest("questo computer non ha un indirizzo di rete")
        ascolto.settimeout(3)
        self._pagina(f"<p>x</p><script>const p=new RTCPeerConnection({{iceServers:[{{urls:'stun:{ip}:"
                     f"{ascolto.getsockname()[1]}'}}]}});p.createDataChannel('a');"
                     "p.createOffer().then(o=>p.setLocalDescription(o))</script>")
        rc.render_problems(self.dir)
        with self.assertRaises(TimeoutError):
            ascolto.recvfrom(2000)


if __name__ == "__main__":
    unittest.main()
