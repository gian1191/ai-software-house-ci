import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import cache_controlli, workspace


class CacheControlliTest(unittest.TestCase):
    def test_cartella_dipende_dalla_variabile(self):
        with mock.patch.dict(os.environ, {cache_controlli.VARIABILE: "/tmp/casa-cache"}):
            self.assertEqual(cache_controlli.cartella_cache("mypy"), Path("/tmp/casa-cache/mypy"))

    def test_senza_variabile_sta_in_runs_della_casa(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(cache_controlli.VARIABILE, None)
            percorso = cache_controlli.cartella_cache("mypy")
        self.assertEqual(percorso.parts[-3:], ("runs", ".cache-controlli", "mypy"))

    def test_typecheck_usa_la_cache_condivisa_non_quella_del_progetto(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {cache_controlli.VARIABILE: "/tmp/casa-cache"}):
            (Path(tmp) / "a.py").write_text("x = 1\n")
            auto = workspace.auto_check(Path(tmp), "typecheck")
            if auto.get("missing"):
                self.skipTest("mypy non installato")
            # K43: la memoria comune si copia nella provvisoria del comando; mypy scrive solo nella copia
            self.assertIn("cp -R /tmp/casa-cache/mypy \"$TMPDIR/mypy\"", auto["command"])
            self.assertIn('--cache-dir="$TMPDIR/mypy"', auto["command"])

    def test_lint_non_scrive_cache_nel_progetto(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.py").write_text("x = 1\n")
            auto = workspace.auto_check(Path(tmp), "lint")
            if auto.get("missing"):
                self.skipTest("ruff non installato")
            self.assertIn("--no-cache", auto["command"])


if __name__ == "__main__":
    unittest.main()
