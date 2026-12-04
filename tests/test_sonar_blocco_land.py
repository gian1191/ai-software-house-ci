import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarBloccoLand(unittest.TestCase):
    def test_land_richiama_il_conteggio(self):
        testo = (BASE / "tools" / "session_sync.sh").read_text(encoding="utf-8")
        self.assertIn("tools.sonar_dopo_land", testo)
        self.assertIn("sonar-blocco.txt", testo)


if __name__ == "__main__":
    unittest.main()
