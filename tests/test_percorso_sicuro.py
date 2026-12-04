import tempfile
import unittest
from pathlib import Path

from tools import percorso_sicuro


class PercorsoSicuroTest(unittest.TestCase):
    def test_dentro_e_fuori(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            self.assertEqual(percorso_sicuro.dentro(base / "a" / "b.txt", base), (base / "a" / "b.txt").resolve())
            with self.assertRaises(ValueError):
                percorso_sicuro.dentro(base / ".." / "fuori.txt", base)
            with self.assertRaises(ValueError):
                percorso_sicuro.dentro(str(base) + "-altro", base)


if __name__ == "__main__":
    unittest.main()
