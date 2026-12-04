"""frontend_controlli: i rami rimasti scoperti (DESIGN.md, dati finti, immagini esterne, multilingua, foto)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import frontend_controlli as fc

PAGINA_OK = ('<html lang="it"><body><h1 data-i18n="a">Ciao</h1><p data-i18n="b">Testo</p><p data-i18n="c">Altro</p>'
             '<button data-lang="en">EN</button><script>const I18N = { it: {}, en: {} };</script></body></html>')


class DesignTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_inizio_del_design_con_intestazione(self):
        (self.dir / "DESIGN.md").write_text("---\ntitolo: x\n---\ncolors:\n  primary: '#112233'\nfont: serif\n")
        testo = fc.design_digest(self.dir)
        self.assertIn("primary", testo)
        self.assertNotIn("titolo", testo)

    def test_pagina_con_multilingua_completo(self):
        self.assertEqual(fc.i18n_problem(PAGINA_OK), "")

    def test_design_gia_presente_e_copia_da_riferimento(self):
        lavoro = self.dir / "lavoro"
        lavoro.mkdir()
        casa = self.dir / "casa"
        cartella = casa / "riferimenti" / "awesome-design-md" / "design-md" / "stripe"
        cartella.mkdir(parents=True)
        (cartella / "DESIGN.md").write_text("# stile stripe\n")
        (lavoro / "DESIGN.md").write_text("già qui")
        self.assertIsNone(fc.seed_design_md("sito web stile stripe", lavoro, casa))
        (lavoro / "DESIGN.md").unlink()
        with mock.patch("builtins.print"):
            self.assertEqual(fc.seed_design_md("sito web stile stripe", lavoro, casa), "stripe")
        self.assertEqual((lavoro / "DESIGN.md").read_text(), "# stile stripe\n")


class ControlliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        for bersaglio, valore in (("tools.sanitize.sanitize_invented", 0), ("tools.sanitize.ensure_html_lang", False),
                                  ("tools.render_check.render_problems", [])):
            patcher = mock.patch(bersaglio, return_value=valore)
            patcher.start()
            self.addCleanup(patcher.stop)
        commit = mock.patch.object(fc, "_commit_quietly")
        commit.start()
        self.addCleanup(commit.stop)

    def gaps(self, html, task="sito web", design=None, **extra):
        (self.dir / "index.html").write_text(html)
        if design:
            (self.dir / "DESIGN.md").write_text(design)
        with mock.patch("builtins.print"):
            return fc.frontend_gaps(task, self.dir, **extra)

    def test_senza_file_non_c_e_niente_da_dire(self):
        self.assertEqual(fc.frontend_gaps("sito web", self.dir), [])

    def test_colore_primario_mai_usato(self):
        voci = self.gaps(PAGINA_OK, design="colors:\n  primary: '#abcdef'\n")
        self.assertTrue(any("#abcdef" in v for v in voci))

    def test_variabili_fatti_immagini_e_numeri(self):
        html = ('<html lang="it"><body><p style="color: var(--mancante)">Fondato nel 1980, chiama +39 06 1234 5678</p>'
                '<img src="https://esempio.com/foto.jpg"></body></html>')
        voci = " | ".join(self.gaps(html))
        for atteso in ("Variabili CSS", "Fatti inventati", "sito esterno", "Numeri inventati"):
            self.assertIn(atteso, voci)

    def test_multilingua_aggiunto_dalla_casa(self):
        with mock.patch("tools.i18n.add_multilingua", return_value=3) as aggiunge:
            self.gaps('<html lang="it"><body><p>Ciao</p></body></html>')
        aggiunge.assert_called_once()

    def test_foto_rimesse_nelle_schede(self):
        def rimetti(radice, make):
            make("a dish", radice / "assets" / "x.jpg")
            return 2
        with mock.patch("tools.render_check.render_problems", return_value=["le 3 schede non hanno foto"]), \
                mock.patch("tools.sanitize.attach_card_photos", side_effect=rimetti), \
                mock.patch("tools.imagegen.generate") as genera:
            self.gaps(PAGINA_OK, task="sito web con foto")
        genera.assert_called_once()


if __name__ == "__main__":
    unittest.main()
