"""Prove di render_check con un browser finto: girano ovunque, anche senza Chrome."""
import contextlib
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from tools import render_check as rc


def png(color, size=(400, 300), noisy=False):
    img = Image.new("RGB", size, color)
    if noisy:
        for x in range(size[0]):
            for y in range(size[1]):
                if (x // 50 + y // 50) % 2:
                    img.putpixel((x, y), (255, 255, 255) if color != (255, 255, 255) else (0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def seq(values):
    """Restituisce i valori uno dopo l'altro; l'ultimo si ripete."""
    items = list(values)
    return lambda: items.pop(0) if len(items) > 1 else items[0]


class FakeTab:
    def __init__(self, boxes=None, shot=None, hero=None, wide=False, overflow=None, found=None):
        self.boxes = boxes if callable(boxes) else (lambda b=boxes: b)
        self.shot = shot or png((255, 255, 255))
        self.hero = hero
        self.wide = wide if callable(wide) else (lambda w=wide: w)
        self.overflow = overflow or []
        self.found = found or []
        self.styles = []

    def evaluate(self, script, arg=None):
        if script == rc.TEXT_BOXES_SCRIPT:
            return self.boxes()
        if script == rc.HERO_BOX_SCRIPT:
            return self.hero
        if script == rc.OVERFLOW_SCRIPT:
            return self.overflow
        if script == rc.PAGE_SCRIPT:
            return list(self.found)
        if "scrollWidth" in script:
            return self.wide()
        if "right > window.innerWidth" in script:
            return ["div.largo"]
        return None

    def on(self, _evento, _funzione):
        pass

    def add_style_tag(self, content=""):
        self.styles.append(content)
        return object()

    def wait_for_timeout(self, _ms):
        pass

    def screenshot(self, full_page=False):
        return self.shot

    def goto(self, *_a, **_k):
        pass

    def close(self):
        pass


def box(rgb=(250, 250, 250), text="Titolo", **extra):
    base = {"i": 0, "hero": "", "path": "body > p", "x": 10, "y": 10, "w": 100, "h": 40, "rgb": rgb, "alpha": 1,
            "align": "left", "size": 16, "bold": False, "text": text}
    base.update(extra)
    return base


def fake_playwright(tab):
    class Browser:
        def new_page(self, **_k):
            return tab

        def close(self):
            pass

    class Chromium:
        def launch(self, **_k):
            return Browser()

    class Pw:
        chromium = Chromium()

    @contextlib.contextmanager
    def manager():
        yield Pw()

    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = manager
    return mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": module})


class ColoreTest(unittest.TestCase):
    def test_luminosita_e_contrasto(self):
        self.assertAlmostEqual(rc._luminance((255, 255, 255)), 1.0, places=3)
        self.assertAlmostEqual(rc._luminance((0, 0, 0)), 0.0, places=3)
        self.assertAlmostEqual(rc._contrast(1.0, 0.0), 21.0, places=1)
        self.assertEqual(rc._contrast(0.5, 0.5), 1.0)
        self.assertLess(rc._luminance((10, 10, 10)), rc._luminance((200, 200, 200)))


class MisuraTest(unittest.TestCase):
    def test_senza_testi_non_misura(self):
        self.assertEqual(rc._measure(FakeTab(boxes=[])), [])

    def test_testo_chiaro_su_bianco_e_illeggibile(self):
        out = rc._measure(FakeTab(boxes=[box()]))
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["ok"])

    def test_testo_scuro_su_bianco_va_bene_e_riquadri_piccoli_si_saltano(self):
        out = rc._measure(FakeTab(boxes=[box(rgb=(0, 0, 0)), box(w=2, text="x")]))
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["ok"])

    def test_testo_scuro_su_sfondo_scuro_e_testo_grande(self):
        out = rc._measure(FakeTab(boxes=[box(rgb=(20, 20, 20), size=30)], shot=png((0, 0, 0))))
        self.assertFalse(out[0]["ok"])
        self.assertTrue(out[0]["mean"] < 0.5)

    def test_contrast_problems_descrive_il_difetto(self):
        self.assertEqual(rc.contrast_problems(FakeTab(boxes=[box(rgb=(0, 0, 0))]), "desktop"), [])
        text = rc.contrast_problems(FakeTab(boxes=[box()]), "desktop")
        self.assertIn("poco leggibile", text[0])
        self.assertIn("[desktop]", text[0])


class FotoVelataTest(unittest.TestCase):
    def test_senza_foto_non_segnala(self):
        self.assertEqual(rc.veiled_photo_problems(FakeTab(hero=None), "desktop"), [])

    def test_foto_uniforme_e_segnalata(self):
        hero = {"x": 0, "y": 0, "w": 300, "h": 200}
        out = rc.veiled_photo_problems(FakeTab(hero=hero, shot=png((10, 10, 10))), "desktop")
        self.assertIn("quasi invisibile", out[0])

    def test_foto_variata_va_bene(self):
        hero = {"x": 0, "y": 0, "w": 300, "h": 200}
        self.assertEqual(rc.veiled_photo_problems(FakeTab(hero=hero, shot=png((0, 0, 0), noisy=True)), "desktop"), [])


class RiparazioniUscitePresto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_nome_pagina_non_valido(self):
        for name in ("../x.html", "a b.html", "x" * 200):
            self.assertEqual(rc.repair_contrast(self.dir, name), 0)
            self.assertEqual(rc.repair_overflow(self.dir, name), 0)

    def test_pagina_o_chrome_mancanti(self):
        self.assertEqual(rc.repair_contrast(self.dir), 0)
        self.assertEqual(rc.repair_overflow(self.dir), 0)
        self.assertEqual(rc.render_problems(self.dir), [])
        (self.dir / "index.html").write_text("<body></body>")
        with mock.patch.object(rc, "CHROME", "/non/esiste"), mock.patch.object(rc, "browser_vero", return_value=None):
            self.assertEqual(rc.repair_contrast(self.dir), 0)
            self.assertEqual(rc.repair_overflow(self.dir), 0)
            self.assertEqual(rc.render_problems(self.dir), [])


class ConBrowserFinto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.page = self.dir / "index.html"
        self.page.write_text("<body><p>x</p></body>")
        patcher = mock.patch.object(rc, "CHROME", str(self.page))  # un file qualunque che esiste
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_with(self, tab, func, *args):
        with fake_playwright(tab):
            return func(self.dir, *args)

    def test_contrasto_senza_difetti_non_scrive(self):
        tab = FakeTab(boxes=[box(rgb=(0, 0, 0))])
        self.assertEqual(self.run_with(tab, rc.repair_contrast), 0)
        self.assertNotIn("Riparazione", self.page.read_text())

    def test_contrasto_ripara_testo_chiaro_su_sfondo_chiaro(self):
        tab = FakeTab(boxes=seq([[box()], [box(rgb=(13, 37, 61))]]))
        self.assertEqual(self.run_with(tab, rc.repair_contrast), 1)
        self.assertIn("Riparazione automatica del contrasto", self.page.read_text())

    def test_contrasto_non_scrive_se_la_riparazione_non_basta(self):
        tab = FakeTab(boxes=[box()])
        self.assertEqual(self.run_with(tab, rc.repair_contrast), 0)
        self.assertNotIn("Riparazione", self.page.read_text())

    def test_contrasto_testo_scuro_su_foto_scura_usa_il_velo(self):
        dark = box(rgb=(20, 20, 20), hero="body > header")
        tab = FakeTab(boxes=seq([[dark], [box(rgb=(255, 255, 255))]]), shot=png((0, 0, 0)))
        self.assertEqual(self.run_with(tab, rc.repair_contrast), 4)
        self.assertIn("::after", self.page.read_text())

    def test_contrasto_senza_hero_usa_il_riquadro(self):
        dark = box(rgb=(20, 20, 20), align="center")
        tab = FakeTab(boxes=seq([[dark], [box(rgb=(255, 255, 255))]]), shot=png((0, 0, 0)))
        self.assertGreaterEqual(self.run_with(tab, rc.repair_contrast), 1)
        self.assertIn("margin-left: auto", self.page.read_text())

    def test_contrasto_errore_del_browser_non_ferma(self):
        with fake_playwright(FakeTab()), mock.patch.object(FakeTab, "goto", side_effect=RuntimeError("boom")):
            self.assertEqual(rc.repair_contrast(self.dir), 0)

    def test_overflow_pagina_stretta_non_scrive(self):
        self.assertEqual(self.run_with(FakeTab(wide=False), rc.repair_overflow), 0)

    def test_overflow_riparato_con_contenitore_flex_e_blocco(self):
        items = [{"path": "body > nav", "flex": True}, {"path": "body > main", "flex": False}]
        tab = FakeTab(wide=seq([True, False]), overflow=items)
        self.assertEqual(self.run_with(tab, rc.repair_overflow), 3)
        text = self.page.read_text()
        self.assertIn("flex-wrap: wrap", text)
        self.assertIn("overflow-wrap: anywhere", text)

    def test_overflow_ultima_risorsa_e_resa(self):
        tab = FakeTab(wide=seq([True, True, False]))
        self.assertEqual(self.run_with(tab, rc.repair_overflow), 2)
        self.assertIn("overflow-x: clip", self.page.read_text())
        tab = FakeTab(wide=True)
        self.assertEqual(self.run_with(tab, rc.repair_overflow), 0)

    def test_overflow_errore_del_browser_non_ferma(self):
        with fake_playwright(FakeTab(wide=True)), mock.patch.object(FakeTab, "goto", side_effect=RuntimeError("boom")):
            self.assertEqual(rc.repair_overflow(self.dir), 0)

    def test_render_problems_raccoglie_difetti_di_desktop_e_telefono(self):
        tab = FakeTab(found=["immagine rotta"], wide=True, boxes=[box()], hero={"x": 0, "y": 0, "w": 300, "h": 200},
                      shot=png((255, 255, 255)))
        out = self.run_with(tab, rc.render_problems)
        self.assertIn("[desktop] immagine rotta", out)
        self.assertIn("[telefono] immagine rotta", out)
        self.assertTrue(any("scorre in orizzontale" in f and "div.largo" in f for f in out))
        self.assertTrue(any("poco leggibile" in f for f in out))
        self.assertTrue(any("quasi invisibile" in f for f in out))

    def test_render_problems_senza_playwright_restituisce_vuoto(self):
        with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
            self.assertEqual(rc.render_problems(self.dir), [])

    def test_render_problems_errore_restituisce_vuoto(self):
        with fake_playwright(FakeTab()), mock.patch.object(FakeTab, "goto", side_effect=RuntimeError("boom")):
            self.assertEqual(rc.render_problems(self.dir), [])


if __name__ == "__main__":
    unittest.main()
