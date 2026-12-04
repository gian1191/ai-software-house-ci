import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestRispostaDirettaB(unittest.TestCase):
    def setUp(self):
        self.testo = (BASE / "tools" / "visual_office.py").read_text(encoding="utf-8")

    def test_send_body_non_esiste_piu(self):
        self.assertNotIn("def send_body", self.testo)
        self.assertNotIn("self.send_body(", self.testo)

    def test_send_json_scrive_il_tipo_dei_dati(self):
        self.assertIn('self.send_header("Content-Type", "text/plain; charset=utf-8")', self.testo)

    def test_send_json_ha_ancora_le_protezioni(self):
        self.assertIn("X-Content-Type-Options", self.testo)
        self.assertIn("Content-Security-Policy", self.testo)


if __name__ == "__main__":
    unittest.main()
