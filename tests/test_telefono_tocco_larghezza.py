import unittest
from pathlib import Path

FOGLIO = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.css").read_text(encoding="utf-8")
APERTURA = "@media (max-width: 760px) {"


class TestTelefonoToccoLarghezza(unittest.TestCase):
    def test_i_campi_vanno_a_tutta_larghezza_sul_telefono(self):
        self.assertIn("flex: 1 1 100%", FOGLIO.partition(APERTURA)[2])

    def test_sul_computer_non_cambia(self):
        self.assertNotIn("flex: 1 1 100%", FOGLIO.partition(APERTURA)[0])


if __name__ == "__main__":
    unittest.main()
