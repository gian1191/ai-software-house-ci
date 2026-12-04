import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

import sys
sys.path.insert(0, str(BASE / "tools" / "hooks"))
from revisione_protetta import COMANDO_REVISORE  # noqa: E402


class TestSonarHook(unittest.TestCase):
    def test_comando_vero_riconosciuto(self):
        self.assertTrue(COMANDO_REVISORE.match("python -m tools.revisore mio-tema"))
        self.assertTrue(COMANDO_REVISORE.match(".venv/bin/python tools/revisore.py mio-tema"))

    def test_comando_con_aggiunte_rifiutato(self):
        self.assertFalse(COMANDO_REVISORE.match("python -m tools.revisore mio-tema; rm -rf x"))

    def test_testo_lungo_non_riconosciuto(self):
        self.assertIsNone(COMANDO_REVISORE.match("python " + "x" * 50000))


if __name__ == "__main__":
    unittest.main()
