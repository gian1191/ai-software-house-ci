import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestParoleSempliciPagina(unittest.TestCase):
    def test_il_pulsante_dice_parole_semplici(self):
        self.assertIn("Parole semplici: sì", HTML)
        self.assertNotIn("Mostra originale", HTML)

    def test_il_suggerimento_spiega_a_cosa_serve(self):
        self.assertIn("Le frasi tecniche sono riscritte in italiano semplice", HTML)


if __name__ == "__main__":
    unittest.main()
