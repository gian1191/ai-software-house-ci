"""Prove di funzioni di tools.workspace: patch, controlli automatici, nomi di modulo, file cambiati, server locale."""
import ast
import os
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from tools import workspace as ws


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()
        git(self.dir, "init", "-q", "-b", "main")
        (self.dir / "a.txt").write_text("uno\n")
        (self.dir / "b.txt").write_text("b\n")
        git(self.dir, "add", ".")
        git(self.dir, "commit", "-q", "-m", "uno")
        self.base = ws.git(self.dir, "rev-parse", "HEAD").strip()


class ApplyDiffTest(RepoTest):
    PATCH = "--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-uno\n+due\n"

    def test_applica_una_patch(self):
        self.assertEqual(ws.apply_diff(self.dir, self.PATCH, []), ["a.txt"])
        self.assertEqual((self.dir / "a.txt").read_text(), "due\n")

    def test_patch_che_non_si_applica(self):
        with self.assertRaisesRegex(ValueError, "non si applica"):
            ws.apply_diff(self.dir, "--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-altro\n+x\n", [])

    def test_percorso_protetto_rifiutato(self):
        with self.assertRaises(ValueError):
            ws.apply_diff(self.dir, self.PATCH, ["a.txt"])


class FileCambiatiTest(RepoTest):
    def test_cambiati_cancellati_e_link(self):
        (self.dir / "a.txt").write_text("due\n")
        (self.dir / "b.txt").unlink()
        (self.dir / "nuovo.sh").write_text("#!/bin/sh\n")
        (self.dir / "nuovo.sh").chmod(0o755)
        os.symlink("a.txt", self.dir / "link")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "due")
        trovati = {f["path"]: f for f in ws.changed_files(self.dir, self.base)}
        self.assertEqual(trovati["a.txt"]["content"], b"due\n")
        self.assertIsNone(trovati["b.txt"]["content"])
        self.assertEqual(trovati["nuovo.sh"]["mode"], "100755")
        self.assertEqual(trovati["link"]["mode"], "120000")
        self.assertEqual(trovati["link"]["content"], b"a.txt")


class NomiDiModuloTest(unittest.TestCase):
    def nomi(self, codice):
        return ws._top_level_names(ast.parse(codice))

    def test_definizioni_import_e_assegnazioni(self):
        nomi = self.nomi("import os.path\nfrom a import b as c\nclass K: pass\nasync def f(): pass\nx = 1\nfor i in []: pass\n")
        self.assertEqual(nomi, {"os", "c", "K", "f", "x", "i"})

    def test_trucchi_che_nascondono_i_nomi(self):
        self.assertIsNone(self.nomi("from a import *\n"))
        self.assertIsNone(self.nomi("def __getattr__(n): pass\n"))


class ControlliAutomaticiTest(unittest.TestCase):
    def cartella(self, **file):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name)
        for nome, testo in file.items():
            percorso = radice / nome.replace("__", "/")
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo)
        return radice

    def test_senza_linguaggio_o_strumento(self):
        self.assertEqual(ws.auto_check(self.cartella(), "lint"), {"missing": None})
        self.assertEqual(ws.auto_check(self.cartella(**{"a.py": ""}), "boh"), {"missing": None})

    def test_python_manca_lo_strumento(self):
        with mock.patch.object(ws.importlib.util, "find_spec", return_value=None):
            self.assertEqual(ws.auto_check(self.cartella(**{"a.py": ""}), "lint"), {"missing": "ruff"})

    def test_python_comandi(self):
        radice = self.cartella(**{"a.py": ""})
        with mock.patch.object(ws.importlib.util, "find_spec", return_value=object()):
            lint = ws.auto_check(radice, "lint")
            tipi = ws.auto_check(radice, "typecheck")
        self.assertIn("ruff check", lint["command"])
        self.assertIn("mypy", tipi["command"])

    def test_js_senza_binari_e_con_binari(self):
        radice = self.cartella(**{"package.json": "{}"})
        self.assertEqual(ws.auto_check(radice, "lint"), {"missing": "eslint"})
        for nome in ("eslint", "tsc"):
            binario = radice / "node_modules" / ".bin" / nome
            binario.parent.mkdir(parents=True, exist_ok=True)
            binario.write_text("")
        self.assertIn("--no-config-lookup", ws.auto_check(radice, "lint")["command"])
        self.assertEqual(ws.auto_check(radice, "typecheck"), {"missing": None})
        (radice / "tsconfig.json").write_text("{}")
        self.assertIn("--noEmit", ws.auto_check(radice, "typecheck")["command"])

    def test_js_con_file_ts_senza_tsconfig(self):
        radice = self.cartella(**{"package.json": "{}", "a.ts": ""})
        binario = radice / "node_modules" / ".bin" / "tsc"
        binario.parent.mkdir(parents=True)
        binario.write_text("")
        with mock.patch.object(ws, "git", return_value="a.ts\n"):
            self.assertIn("--skipLibCheck", ws.auto_check(radice, "typecheck")["command"])


class ServerLocaleTest(unittest.TestCase):
    def test_serve_una_cartella(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "index.html").write_text("ciao")
            server, porta = ws.serve_directory(Path(d))
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/index.html", timeout=5) as r:
                    self.assertEqual(r.read(), b"ciao")
            finally:
                server.shutdown()
                server.server_close()

    def test_il_log_resta_muto(self):
        self.assertIsNone(ws._QuietHandler.log_message(object(), "x"))


if __name__ == "__main__":
    unittest.main()
