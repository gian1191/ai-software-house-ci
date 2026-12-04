import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


import sys

sys.path.insert(0, str(BASE))
from tools import sanitize  # noqa: E402


class TestSonarSanitizeEtichetta(unittest.TestCase):
    def test_etichetta_vuota_riconosciuta(self):
        self.assertIsNotNone(sanitize.LABEL_ONLY_RE.search("<p>Tel: </p>"))
        self.assertIsNotNone(sanitize.LABEL_ONLY_RE.search("<span> P. IVA </span>"))

    def test_etichetta_con_numero_non_riconosciuta(self):
        self.assertIsNone(sanitize.LABEL_ONLY_RE.search("<p>Tel: 333 1234567</p>"))

    def test_testo_lungo_senza_chiusura(self):
        self.assertIsNone(sanitize.LABEL_ONLY_RE.search("<p>" + "tel" + " :" * 20000))


if __name__ == "__main__":
    unittest.main()
