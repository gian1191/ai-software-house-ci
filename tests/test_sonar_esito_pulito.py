import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarEsitoPulito(unittest.TestCase):
    def test_passa_solo_senza_segnalazioni(self):
        testo = (BASE / "tools" / "qa_tools.py").read_text(encoding="utf-8")
        self.assertIn('report["issues_total"] == 0', testo)


if __name__ == "__main__":
    unittest.main()
