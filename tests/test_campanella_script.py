import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "templates" / "office" / "campanella.js"


class TestCampanellaScript(unittest.TestCase):
    def setUp(self):
        self.testo = SCRIPT.read_text(encoding="utf-8")

    def test_chiama_le_tre_strade_delle_notifiche(self):
        for strada in ("/api/notifiche", "/api/notifiche/letta", "/api/notifiche/tutte"):
            self.assertIn(strada, self.testo)

    def test_ha_il_pannello_e_la_barra(self):
        self.assertIn("campanella-pannello", self.testo)
        self.assertIn("header.bar", self.testo)

    def test_scrive_i_testi_senza_html_del_server(self):
        self.assertIn("textContent", self.testo)
        self.assertNotIn("innerHTML", self.testo)

    def test_niente_console_log(self):
        self.assertNotIn("console.log", self.testo)


if __name__ == "__main__":
    unittest.main()
