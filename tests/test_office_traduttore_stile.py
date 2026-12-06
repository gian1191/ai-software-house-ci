import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
CSS = (OFFICE / "office.css").read_text(encoding="utf-8")


class TestStileTraduttore(unittest.TestCase):
    def test_il_pulsante_ha_il_suo_stile(self):
        self.assertIn("#traduttore {", CSS)

    def test_l_originale_nel_dettaglio_ha_il_suo_stile(self):
        self.assertIn(".modal details.orig", CSS)


if __name__ == "__main__":
    unittest.main()
