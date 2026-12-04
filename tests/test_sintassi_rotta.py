import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import sintassi_rotta


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class SintassiRottaTest(unittest.TestCase):
    def test_file_rotti_dal_feedback(self):
        fb = "Analisi statica:\ntools/a.py:246: errore di sintassi: unexpected indent\ntools/b.py:3: error: x [y]"
        self.assertEqual(sintassi_rotta.file_rotti(fb), {"tools/a.py"})
        self.assertEqual(sintassi_rotta.file_rotti(""), set())

    def test_ripetuti_solo_se_in_tutti_gli_ultimi_cicli(self):
        self.assertEqual(sintassi_rotta.ripetuti([{"a.py"}, {"a.py", "b.py"}]), ["a.py"])
        self.assertEqual(sintassi_rotta.ripetuti([{"a.py"}, set()]), [])
        self.assertEqual(sintassi_rotta.ripetuti([{"a.py"}]), [])

    def test_azzera_rimette_il_vecchio_e_toglie_il_nuovo(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            _git(cwd, "init", "-q", "-b", "main")
            _git(cwd, "config", "user.email", "t@t")
            _git(cwd, "config", "user.name", "t")
            (cwd / "vecchio.py").write_text("x = 1\n")
            _git(cwd, "add", "-A")
            _git(cwd, "commit", "-q", "-m", "base")
            (cwd / "vecchio.py").write_text("def f(:\n")
            (cwd / "nuovo.py").write_text("def g(:\n")
            fatti = sintassi_rotta.azzera(cwd, ["vecchio.py", "nuovo.py", "../fuori.py"], base="HEAD")
            self.assertEqual(sorted(fatti), ["nuovo.py", "vecchio.py"])
            self.assertEqual((cwd / "vecchio.py").read_text(), "x = 1\n")
            self.assertFalse((cwd / "nuovo.py").exists())

    def test_istruzione_cita_i_file(self):
        self.assertIn("a.py", sintassi_rotta.istruzione(["a.py"]))


if __name__ == "__main__":
    unittest.main()
