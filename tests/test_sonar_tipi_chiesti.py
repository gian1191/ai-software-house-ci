import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarTipiChiesti(unittest.TestCase):
    def test_chiede_anche_i_difetti_di_qualita(self):
        testo = (BASE / "tools" / "qa_tools.py").read_text(encoding="utf-8")
        self.assertIn('"types": "BUG,VULNERABILITY,CODE_SMELL"', testo)


if __name__ == "__main__":
    unittest.main()
