import unittest
from pathlib import Path


class TestRilanciataNellUfficio(unittest.TestCase):
    """Test che verifica che una sessione rilanciata compaia tra le attive."""

    def test_una_sessione_rilanciata_conta_tra_le_attive(self):
        JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js").read_text()
        self.assertIn('["in corso", "rilanciata"]', JS)


if __name__ == "__main__":
    unittest.main()
