"""frontend_gaps: le riparazioni automatiche della casa (lingua, dati inventati, foto, scorrimento, contrasto) con finti controlli."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import frontend_controlli as fc

PAGINA = "<html><head><style>p{color:#111}</style></head><body><p>Ciao</p></body></html>"


class Riparazioni(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "index.html").write_text(PAGINA)
        patch = mock.patch.multiple("tools.sanitize", ensure_html_lang=mock.DEFAULT, sanitize_invented=mock.DEFAULT,
                                    attach_card_photos=mock.DEFAULT)
        self.san = patch.start()
        self.addCleanup(patch.stop)
        self.san["ensure_html_lang"].return_value = False
        self.san["sanitize_invented"].return_value = 0
        self.render = mock.patch("tools.render_check.render_problems", return_value=[]).start()
        self.addCleanup(mock.patch.stopall)
        self.commit = mock.patch.object(fc, "_commit_quietly").start()

    def gaps(self, task="sito solo italiano"):
        return fc.frontend_gaps(task, self.root)

    def test_lingua_e_dati_inventati_vengono_riparati_e_salvati(self):
        self.san["ensure_html_lang"].return_value = True
        self.san["sanitize_invented"].return_value = 2
        self.gaps()
        messaggi = [c.args[1] for c in self.commit.call_args_list]
        self.assertEqual(len(messaggi), 2)
        self.assertIn("lingua", messaggi[0])
        self.assertIn("dati inventati", messaggi[1])

    def test_schede_senza_foto_vengono_rimesse(self):
        (self.root / "index.html").write_text(PAGINA.replace("<p>", '<img src="assets/a.jpg" alt="a"><p>'))
        self.render.side_effect = [["schede senza foto"], []]
        self.san["attach_card_photos"].return_value = 3
        self.assertEqual(self.gaps("sito con foto solo italiano"), [])
        self.assertEqual(self.render.call_count, 2)
        self.assertIn("foto rimesse", self.commit.call_args.args[1])

    def test_schede_senza_foto_ma_nessuna_da_rimettere(self):
        self.render.return_value = ["schede senza foto"]
        self.san["attach_card_photos"].return_value = 0
        gaps = self.gaps("sito con foto solo italiano")
        self.assertIn("Difetti nella pagina", gaps[-1])

    def test_scorrimento_orizzontale_riparato(self):
        self.render.side_effect = [["la pagina scorre in orizzontale"], []]
        with mock.patch("tools.render_check.repair_overflow", return_value=4):
            self.assertEqual(self.gaps(), [])
        self.assertIn("scorrimento orizzontale", self.commit.call_args.args[1])

    def test_contrasto_riparato(self):
        self.render.side_effect = [["testo poco leggibile"], []]
        with mock.patch("tools.render_check.repair_contrast", return_value=5):
            self.assertEqual(self.gaps(), [])
        self.assertIn("contrasto", self.commit.call_args.args[1])

    def test_difetto_non_riparabile_resta_nei_gaps(self):
        self.render.return_value = ["testo poco leggibile"]
        with mock.patch("tools.render_check.repair_contrast", return_value=0):
            gaps = self.gaps()
        self.assertIn("poco leggibile", gaps[-1])


class SeedDesign(unittest.TestCase):
    def test_senza_cartella_dei_design_non_copia(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(fc.seed_design_md("crea un sito web in stile stripe", Path(tmp), Path(tmp) / "casa"))

    def test_copia_che_fallisce_viene_registrata_e_ignorata(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa, lavoro = Path(tmp) / "casa", Path(tmp) / "lavoro"
            cartella = casa / "riferimenti" / "awesome-design-md" / "design-md" / "stripe"
            cartella.mkdir(parents=True)
            (cartella / "DESIGN.md").write_text("primary: #635bff")
            lavoro.mkdir()
            with mock.patch.object(fc, "is_frontend_task", return_value=True), \
                    mock.patch("builtins.open", side_effect=OSError("negato")), \
                    self.assertLogs(fc.log, "WARNING"):
                self.assertIsNone(fc.seed_design_md("sito in stile stripe", lavoro, casa))


if __name__ == "__main__":
    unittest.main()
