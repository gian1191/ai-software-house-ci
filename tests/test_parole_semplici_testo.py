import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "traduttore.js").read_text(encoding="utf-8")


class TestParoleSemplici(unittest.TestCase):
    def test_la_scritta_dice_se_le_parole_semplici_sono_accese(self):
        self.assertIn('"Parole semplici: sì"', JS)
        self.assertIn('"Parole semplici: no"', JS)

    def test_le_vecchie_scritte_non_ci_sono_piu(self):
        self.assertNotIn("Mostra originale", JS)
        self.assertNotIn('"Testo semplice"', JS)


if __name__ == "__main__":
    unittest.main()
