"""Rami rimasti scoperti di i18n e render_check."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import i18n
from tools import render_check as rc
from tests.test_render_check_finto import FakeTab, fake_playwright


class I18nRamiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_testo_dentro_uno_script_non_si_traduce(self):
        html = '<body><script>var a = "<p>Ciao mondo</p>";</script><p>Benvenuti qui</p></body>'
        trovati = i18n._candidates(html)
        self.assertEqual([n["inner"] for n in trovati], ["Benvenuti qui"])

    def test_apertura_che_finisce_con_barra(self):
        # il lettore dei tag non le dà mai, ma il ritocco difende comunque il ">" preceduto da "/"
        html = "<body><p/>Ciao mondo</p></body>"
        (self.dir / "index.html").write_text(html)
        nodo = {"tag": "p", "start": 6, "open_end": 10, "end": 25, "inner": "Ciao mondo"}
        with mock.patch.object(i18n, "_candidates", return_value=[nodo]):
            self.assertEqual(i18n.add_multilingua(self.dir), 1)
        self.assertIn('<p data-i18n="t1"/>', (self.dir / "index.html").read_text())

    def test_senza_chiusura_del_body_non_si_tocca(self):
        (self.dir / "index.html").write_text("<p>Ciao mondo</p><body")
        self.assertEqual(i18n.add_multilingua(self.dir), 0)


class RenderRamiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def test_percorso_con_caratteri_strani(self):
        cartella = self.base / "a$b"
        cartella.mkdir()
        (cartella / "index.html").write_text("<body></body>")
        self.assertEqual(rc.repair_contrast(cartella), 0)

    def test_pagina_che_punta_fuori_dalla_cartella(self):
        cartella = self.base / "lavoro"
        cartella.mkdir()
        fuori = self.base / "fuori.html"
        fuori.write_text("<body></body>")
        (cartella / "index.html").symlink_to(fuori)
        self.assertEqual(rc.repair_contrast(cartella), 0)

    def test_misura_senza_esito_non_fa_nulla(self):
        cartella = self.base / "lavoro"
        cartella.mkdir()
        pagina = cartella / "index.html"
        pagina.write_text("<body><p>x</p></body>")
        incerto = [{"ok": False, "mean": float("nan"), "path": "body > p", "hero": "", "text": "x"}]
        with mock.patch.object(rc, "CHROME", str(pagina)), mock.patch.object(rc, "_measure", return_value=incerto), \
                fake_playwright(FakeTab()):
            self.assertEqual(rc.repair_contrast(cartella), 0)


if __name__ == "__main__":
    unittest.main()
