"""Controlli meccanici sul frontend: colore del brand, immagine chiesta, dati finti."""
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import orchestrator

DESIGN = '---\nname: x\n---\ncolors:\n  primary: "#533afd"\n  ink: "#0d253d"\n'


class TestFrontendGaps(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        cleaner = mock.patch("tools.sanitize.sanitize_invented", return_value=0)  # qui si prova il rilevamento
        cleaner.start()
        self.addCleanup(cleaner.stop)
        patcher = mock.patch("tools.render_check.render_problems", return_value=[])  # il browser ha un test suo
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, text):
        (self.root / name).write_text(text)

    def test_colore_primario_mancante(self):
        self.write("DESIGN.md", DESIGN)
        self.write("index.html", "<style>:root{--accent:#0284c7}</style>")
        self.assertTrue(any("#533afd" in g for g in orchestrator.frontend_gaps("landing", self.root)))

    def test_colore_primario_presente(self):
        self.write("DESIGN.md", DESIGN)
        self.write("index.html", "<style>:root{--accent:#533AFD}</style>")
        self.assertEqual(orchestrator.frontend_gaps("landing", self.root), [])

    def test_immagine_chiesta_ma_assente(self):
        self.write("index.html", "<h1>Ciao</h1>")
        gaps = orchestrator.frontend_gaps("landing con un'immagine hero", self.root)
        self.assertTrue(any("IMMAGINE:" in g for g in gaps))

    def test_immagine_usata(self):
        self.write("index.html", '<img src="assets/hero.jpg" alt="porto">')
        self.assertEqual(orchestrator.frontend_gaps("landing con un'immagine hero", self.root), [])

    def test_dati_finti(self):
        self.write("index.html", "<p>Tel +39 0185 123456</p>")
        self.assertTrue(any("Dati finti" in g for g in orchestrator.frontend_gaps("landing", self.root)))

    def test_variabili_css_non_definite(self):
        self.write("index.html", "<style>:root{--a:#fff} p{color:var(--a)} b{color:var(--b)} i{color:var(--c, red)}</style>")
        gaps = orchestrator.frontend_gaps("landing", self.root)
        self.assertTrue(any("--b" in g and "--a" not in g.split(":")[1] for g in gaps), gaps)

    def test_senza_file_frontend(self):
        self.write("main.py", "print(1)")
        self.assertEqual(orchestrator.frontend_gaps("landing", self.root), [])


if __name__ == "__main__":
    unittest.main()
