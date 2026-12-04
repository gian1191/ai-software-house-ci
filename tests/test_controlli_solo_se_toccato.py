import subprocess
import tempfile
import unittest
from pathlib import Path

import orchestrator


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.email=a@b.c", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


class ControlliSoloSeToccatoTest(unittest.TestCase):
    def repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        git(root, "init", "-q")
        (root / "ufficio.html").write_text("<html><body>Ufficio</body></html>")
        (root / "a.py").write_text("x = 1\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        base = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        return root, base

    def test_modifica_solo_python_non_attiva_i_controlli_dei_siti(self):
        root, base = self.repo()
        (root / "a.py").write_text("x = 2\n")
        git(root, "commit", "-qam", "python")
        self.assertFalse(orchestrator.touches_page_files(root, base))

    def test_modifica_a_una_pagina_attiva_i_controlli(self):
        root, base = self.repo()
        (root / "index.html").write_text("<html><body>Ciao</body></html>")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "pagina")
        self.assertTrue(orchestrator.touches_page_files(root, base))

    def test_css_e_javascript_contano_come_pagina(self):
        root, base = self.repo()
        (root / "stile.css").write_text("a{}")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "css")
        self.assertTrue(orchestrator.touches_page_files(root, base))

    def test_senza_git_si_controlla_per_prudenza(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(orchestrator.touches_page_files(Path(tmp), "abc"))


if __name__ == "__main__":
    unittest.main()
