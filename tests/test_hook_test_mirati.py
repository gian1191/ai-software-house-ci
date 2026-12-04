import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "hooks"))
import test_mirati_hook  # noqa: E402

from tools import test_mirati_land  # noqa: E402


class TestHookTestMirati(unittest.TestCase):
    def test_suite_completa_bloccata(self):
        d = test_mirati_hook.decidi
        for c in ("python -m unittest discover -s tests", ".venv/bin/python -m pytest",
                  "pytest -q", "python -m tools.load_guard run suite -- python -m unittest discover -s tests"):
            self.assertEqual(d(c)[0], "blocca", c)

    def test_mirati_e_altro_passano(self):
        d = test_mirati_hook.decidi
        for c in ("python -m unittest tests.test_a tests.test_b", "pytest tests/test_a.py -q",
                  "python -m unittest discover -s tests -k nome", "SUITE_COMPLETA=1 python -m unittest discover",
                  "tools/session_sync.sh land x", "grep pytest requirements.txt", "ls", ""):
            self.assertIsNone(d(c), c)


class TestComandoLand(unittest.TestCase):
    def _git(self, cwd, *a):
        subprocess.run(["git", "-C", cwd, *a], check=True, capture_output=True)

    def _salva(self, cwd, messaggio):
        self._git(cwd, "add", ".")
        self._git(cwd, "-c", "user.email=a@b.c", "-c", "user.name=x", "commit", "-qm", messaggio)

    def test_documenti_e_moduli_mirati(self):
        with tempfile.TemporaryDirectory() as t:
            self._git(t, "init", "-q")
            (Path(t) / "tests").mkdir()
            (Path(t) / "a.py").write_text("x=1\n")
            (Path(t) / "tests" / "test_a.py").write_text("import a\n")
            (Path(t) / "n.md").write_text("a\n")
            self._salva(t, "1")
            (Path(t) / "n.md").write_text("b\n")
            self._salva(t, "2")
            self.assertIsNone(test_mirati_land.scelta(Path(t), "HEAD~1"))
            (Path(t) / "a.py").write_text("x=2\n")
            self._salva(t, "3")
            self.assertEqual(test_mirati_land.scelta(Path(t), "HEAD~1").moduli, ["test_a"])


if __name__ == "__main__":
    unittest.main()
