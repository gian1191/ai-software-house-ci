"""Test di sicurezza per path traversal in repair_contrast."""
import tempfile
import unittest
from pathlib import Path

from tools.render_check import repair_contrast


class RepairContrastPathTraversalTest(unittest.TestCase):
    def test_path_traversal_padre_ritorna_zero(self):
        """../x.html non deve creare file fuori dalla cartella di lavoro."""
        with tempfile.TemporaryDirectory() as tmp:
            worktree = Path(tmp)
            # Crea un file index.html valido per non fallire prima del check path
            (worktree / "index.html").write_text("<html><body>Test</body></html>")
            result = repair_contrast(worktree, "../x.html")
            self.assertEqual(result, 0)
            # Verifica che nessun file sia stato creato fuori dalla worktree
            self.assertFalse((worktree.parent / "x.html").exists())

    def test_path_sottocartella_inesistente_ritorna_zero(self):
        """sotto/x.html non deve creare file fuori dalla cartella di lavoro."""
        with tempfile.TemporaryDirectory() as tmp:
            worktree = Path(tmp)
            (worktree / "index.html").write_text("<html><body>Test</body></html>")
            result = repair_contrast(worktree, "sotto/x.html")
            self.assertEqual(result, 0)
            # Verifica che la sottocartella non sia stata creata
            self.assertFalse((worktree / "sotto").exists())


if __name__ == "__main__":
    unittest.main()
