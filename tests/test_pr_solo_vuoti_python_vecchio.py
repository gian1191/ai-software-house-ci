"""Il file deve importarsi anche con Python 3.9."""
import unittest
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "tools" / "pr_solo_vuoti.py"


class PythonVecchio(unittest.TestCase):
    def test_annotazioni_rimandate(self):
        self.assertIn("\nfrom __future__ import annotations\n", FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
