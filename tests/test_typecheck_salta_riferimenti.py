import tempfile
import unittest
from pathlib import Path
import importlib.util

from tools import workspace


class TypecheckSkipRiferimentiTest(unittest.TestCase):
    def test_typecheck_excludes_riferimenti_folder(self):
        # Salta se mypy non è installato
        if importlib.util.find_spec("mypy") is None:
            self.skipTest("mypy non installato")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Crea un file Python nella root
            (root / "a.py").write_text("x: int = 1\n")
            # Crea la cartella riferimenti con un file omonimo che causerebbe conflitto
            (root / "riferimenti").mkdir(parents=True, exist_ok=True)
            (root / "riferimenti" / "a.py").write_text("y: str = 'test'\n")

            result = workspace.auto_check(root, "typecheck")

            # Verifica che il comando contenga l'esclusione per "riferimenti"
            self.assertIn("tool", result)
            self.assertEqual(result["tool"], "mypy")
            self.assertIn("riferimenti", result["command"])
            self.assertIn("--exclude", result["command"])


if __name__ == "__main__":
    unittest.main()
