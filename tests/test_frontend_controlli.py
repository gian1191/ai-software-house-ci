"""Le regole dei siti vivono in tools/frontend_controlli.py; orchestrator le espone con gli stessi nomi."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator
from tools import frontend_controlli

NOMI = ("false_css_claims", "frontend_gaps", "_commit_quietly", "FRONTEND_KEYWORDS", "is_frontend_task", "design_digest", "page_outline", "i18n_problem", "seed_design_md",
        "FRONTEND_FILES", "IMAGE_WANTED_RE", "IMAGE_USED_RE", "FAKE_DATA_RE", "PHONE_RE",
        "CARD_WORDS_RE", "FACT_RE", "VAT_RE", "MONOLINGUAL_RE")


class TestFrontendControlli(unittest.TestCase):
    def test_orchestrator_espone_gli_stessi_oggetti(self):
        for nome in NOMI:
            self.assertIs(getattr(orchestrator, nome), getattr(frontend_controlli, nome), nome)

    def test_le_regole_riconoscono_i_casi_noti(self):
        c = frontend_controlli
        self.assertTrue(c.IMAGE_WANTED_RE.search("metti una foto del locale"))
        self.assertTrue(c.IMAGE_USED_RE.search('<img src="assets/hero.jpg">'))
        self.assertTrue(c.FAKE_DATA_RE.search("Lorem ipsum dolor"))
        self.assertTrue(c.PHONE_RE.search("chiama +39 333 123 4567"))
        self.assertTrue(c.FACT_RE.search("nel 1998 abbiamo aperto"))
        self.assertTrue(c.VAT_RE.search("P.IVA 12345678901"))
        self.assertTrue(c.MONOLINGUAL_RE.search("sito solo italiano"))
        self.assertIn(".html", c.FRONTEND_FILES)

    def test_funzioni_della_pagina(self):
        c = frontend_controlli
        self.assertTrue(c.is_frontend_task("crea una landing page"))
        self.assertFalse(c.is_frontend_task("sistema il file style.css"))
        self.assertIn("data-i18n", c.i18n_problem("<p>ciao</p>"))
        self.assertEqual(c.design_digest(Path(tempfile.mkdtemp())), "")
        self.assertEqual(c.page_outline(Path(tempfile.mkdtemp())), "")

    def test_outline_di_una_pagina(self):
        radice = Path(tempfile.mkdtemp())
        (radice / "index.html").write_text('<section id="orari"><h2>Orari</h2></section><img src="a.jpg">')
        uscita = frontend_controlli.page_outline(radice)
        self.assertIn('sezione id="orari"', uscita)
        self.assertIn("immagine: a.jpg", uscita)

    def test_seed_senza_task_di_interfaccia_non_fa_niente(self):
        radice = Path(tempfile.mkdtemp())
        self.assertIsNone(frontend_controlli.seed_design_md("sistema il backend", radice, radice))

    def test_frontend_gaps_vive_nel_modulo(self):
        radice = Path(tempfile.mkdtemp())
        (radice / "index.html").write_text("<html lang='it'><body>Lorem ipsum</body></html>")
        with mock.patch("tools.sanitize.sanitize_invented", return_value=0), \
                mock.patch("tools.render_check.render_problems", return_value=[]):
            gaps = frontend_controlli.frontend_gaps("pagina", radice)
        self.assertTrue(any("Dati finti" in g for g in gaps))

    def test_commit_quietly_non_solleva(self):
        with mock.patch.object(frontend_controlli.workspace, "commit_all", side_effect=RuntimeError("git rotto")):
            frontend_controlli._commit_quietly(Path(tempfile.mkdtemp()), "x")

    def test_false_css_claims_scarta_le_accuse_sbagliate(self):
        radice = Path(tempfile.mkdtemp())
        (radice / "style.css").write_text(":root{--accent:#fff}")
        sbagliata = {"problema": "la variabile --accent non è definita"}
        giusta = {"problema": "la variabile --altro non è definita"}
        self.assertEqual(frontend_controlli.false_css_claims([sbagliata, giusta], radice), [sbagliata])


if __name__ == "__main__":
    unittest.main()
