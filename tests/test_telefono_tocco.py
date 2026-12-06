import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.css").read_text(encoding="utf-8")


class TestTelefonoTocco(unittest.TestCase):
    def blocco(self):
        return CSS.split("@media (max-width: 760px) {", 1)[1]

    def test_i_campi_sono_alti_abbastanza_per_il_dito(self):
        self.assertIn("min-height: 40px", self.blocco())

    def test_i_campi_vanno_a_tutta_larghezza(self):
        self.assertIn("flex: 1 1 100%", self.blocco())

    def test_vale_solo_sugli_schermi_stretti(self):
        prima = CSS.split("@media (max-width: 760px) {", 1)[0]
        self.assertNotIn("min-height: 40px", prima)


if __name__ == "__main__":
    unittest.main()
