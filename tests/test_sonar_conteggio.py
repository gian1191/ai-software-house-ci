import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from tools.sonar_conteggio import peggiorato  # noqa: E402


class TestSonarConteggio(unittest.TestCase):
    def test_numero_che_sale_e_peggiorato(self):
        self.assertTrue(peggiorato(8, 14))

    def test_numero_uguale_o_che_scende_non_e_peggiorato(self):
        self.assertFalse(peggiorato(14, 14))
        self.assertFalse(peggiorato(14, 3))


if __name__ == "__main__":
    unittest.main()
