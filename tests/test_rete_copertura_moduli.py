"""Prove dei moduli della rete anti-regressione con repository finti e programmi lanciati come script."""
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import copertura_js, copertura_shell, fix_con_prova, non_rompere

RADICE = Path(__file__).resolve().parent.parent


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def finto_repo(d):
    d = Path(d)
    for argv in (["init", "-q", "-b", "main"], ["config", "user.email", "a@b.c"], ["config", "user.name", "t"]):
        git(d, *argv)
    (d / "tools").mkdir()
    (d / "tests").mkdir()
    (d / "tools" / "a.py").write_text("def f():\n    pass\n\n\ndef g():\n    pass\n")
    (d / "tools" / "b.py").write_text("from tools import a\na.f()\n")
    (d / "tests" / "test_b.py").write_text("def test_uno(): pass\ndef test_due(): pass\n")
    git(d, "add", "-A")
    git(d, "commit", "-qm", "base")
    git(d, "branch", "base")
    return d


class TestFixConProvaEdEsecuzione(unittest.TestCase):
    def test_git_vero_e_main_come_script(self):
        self.assertIn("git version", fix_con_prova._git("--version"))
        with mock.patch.object(sys, "argv", ["x", "a b"]), self.assertRaises(SystemExit) as uscita, redirect_stdout(io.StringIO()):
            runpy.run_module("tools.fix_con_prova", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class TestNonRompereSuRepoFinto(unittest.TestCase):
    def test_simbolo_tolto_e_prove_sparite(self):
        with tempfile.TemporaryDirectory() as d:
            d = finto_repo(d)
            (d / "tools" / "a.py").write_text("def g():\n    pass\n")
            (d / "tests" / "test_b.py").write_text("def test_uno(): pass\n")
            git(d, "commit", "-qam", "Nuova cosa")
            esiti = non_rompere.problemi("base", d)
            self.assertTrue(any("`f` è stato tolto" in e for e in esiti), esiti)
            self.assertTrue(any("spariscono più prove" in e for e in esiti), esiti)
            (d / "tools" / "x.py").write_text("x=1\n")
            git(d, "add", "-A")
            git(d, "commit", "-qm", "test-prove-tolte: voluto")
            self.assertFalse(any("spariscono" in e for e in non_rompere.problemi("base", d)))

    def test_prove_dipendenti_e_main(self):
        with tempfile.TemporaryDirectory() as d:
            d = finto_repo(d)
            (d / "tests" / "test_uso.py").write_text("from tools import b\n")
            (d / "tools" / "a.py").write_text("def f():\n    return 1\n")
            git(d, "add", "-A")
            git(d, "commit", "-qm", "cambio a")
            self.assertEqual(non_rompere.prove_dipendenti("base", d), ["test_uso"])
        with mock.patch.object(sys, "argv", ["x", "a b"]), self.assertRaises(SystemExit) as uscita, redirect_stdout(io.StringIO()):
            runpy.run_module("tools.non_rompere", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class TestCoperturaJsRari(unittest.TestCase):
    def test_misura_senza_prove_e_senza_lcov(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(copertura_js.misura(Path(d)), {})
            (Path(d) / "tests" / "js").mkdir(parents=True)
            (Path(d) / "tests" / "js" / "a.test.js").write_text("")
            with mock.patch.object(copertura_js.subprocess, "run", return_value=mock.Mock(returncode=0)):
                self.assertEqual(copertura_js.misura(Path(d)), {})
            with mock.patch.object(copertura_js.subprocess, "run", return_value=mock.Mock(returncode=1, stdout="x", stderr="y")), \
                    self.assertRaises(RuntimeError):
                copertura_js.misura(Path(d))

    def test_aggiorna_non_abbassa_la_base(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "templates").mkdir()
            (Path(d) / "templates" / "a.js").write_text("")
            base = Path(d) / "base.json"
            base.write_text(json.dumps({"templates/a.js": 80.0}))
            with mock.patch.object(copertura_js, "BASE_JSON", base), mock.patch.object(copertura_js, "misura", return_value={}), \
                    mock.patch.object(copertura_js, "tutti_i_js", return_value=["templates/a.js"]), redirect_stdout(io.StringIO()):
                self.assertEqual(copertura_js.main(["--aggiorna"]), 0)
            self.assertEqual(json.loads(base.read_text())["templates/a.js"], 80.0)
        with mock.patch.object(sys, "argv", ["x", "a b"]), self.assertRaises(SystemExit) as uscita, redirect_stdout(io.StringIO()):
            runpy.run_module("tools.copertura_js", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class TestCoperturaShell(unittest.TestCase):
    def test_righe_eseguibili(self):
        testo = "\n".join(["#!/bin/bash", "# commento", "", "set -e", "f() {", "  echo uno", "}", "if x; then", "  y=\"a", "  b\"", "else", "  echo due", "fi",
                           "cat <<EOF", "dentro", "EOF", "case $1 in", "  a) ;;", "  b|c)", "    echo c;;", "esac", "z=1 \\", "  2", "w=1  # cov-skip"])
        self.assertEqual(sorted(copertura_shell.righe_eseguibili(testo)), [4, 6, 8, 9, 12, 14, 17, 20, 22])

    def test_traccia_con_copia_e_percentuale(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "tools").mkdir()
            (d / "tools" / "x.sh").write_text("echo a\necho b\n")
            traccia = "+@@/tmp/altro/tools/x.sh:1@@ echo a\n+@@/fuori/y.sh:3@@ x\n+@@tools/x.sh:2@@ echo b\n"
            visti = copertura_shell.leggi_traccia(traccia, d, ["tools/x.sh"])
            self.assertEqual(visti, {"tools/x.sh": {1, 2}})
            self.assertEqual(copertura_shell.percentuale("tools/x.sh", {"tools/x.sh": {1}}, d), (50.0, [2]))
            (d / "tools" / "vuoto.sh").write_text("# solo commento\n")
            self.assertEqual(copertura_shell.percentuale("tools/vuoto.sh", {}, d), (100.0, []))
            self.assertEqual(copertura_shell.script_shell(d), ["tools/vuoto.sh", "tools/x.sh"])

    def test_prove_che_nominano_e_misura(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "tests").mkdir()
            (d / "tools").mkdir()
            (d / "tools" / "x.sh").write_text("echo ciao\n")
            (d / "tests" / "test_x.py").write_text(
                "import subprocess, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        subprocess.run(['bash', 'tools/x.sh'], check=True, capture_output=True)\n")
            self.assertEqual(copertura_shell.prove_che_nominano("tools/x.sh", d), ["tests.test_x"])
            self.assertEqual(copertura_shell.misura(["tools/senza.sh"], d), {})
            visti = copertura_shell.misura(["tools/x.sh"], d)
            self.assertEqual(visti.get("tools/x.sh"), {1})

    def test_aggiorna_controlla_e_principale(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            base = d / "base.json"
            with mock.patch.object(copertura_shell, "BASE_JSON", base), mock.patch.object(copertura_shell, "script_shell", return_value=["tools/x.sh"]), \
                    mock.patch.object(copertura_shell, "misura", return_value={"tools/x.sh": {1}}), \
                    mock.patch.object(copertura_shell, "percentuale", return_value=(100.0, [])), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(copertura_shell.main(["--aggiorna"]), 0)
                self.assertEqual(json.loads(base.read_text()), {"tools/x.sh": 100.0})
                self.assertEqual(copertura_shell.main([]), 0)
                self.assertIn("100.0%", out.getvalue())
                self.assertEqual(copertura_shell.main(["--controlla", "a b"]), 2)

    def test_main_controlla_con_riferimento_valido(self):
        with mock.patch.object(copertura_shell, "controlla", return_value=0) as finto:
            self.assertEqual(copertura_shell.main(["--controlla", "origin/sviluppo"]), 0)
            self.assertEqual(copertura_shell.main(["--controlla"]), 0)
        self.assertEqual([c.args[0] for c in finto.call_args_list], ["origin/sviluppo", "origin/main"])

    def test_controlla_nessuno_script_toccato_nuovo_non_coperto_e_sotto_la_base(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            base = d / "base.json"
            base.write_text(json.dumps({"tools/x.sh": 100.0}))
            patch = mock.patch.object(copertura_shell, "BASE_JSON", base), mock.patch.object(copertura_shell, "script_shell", return_value=["tools/x.sh"])
            with patch[0], patch[1], redirect_stdout(io.StringIO()):
                with mock.patch("tools.land_checks.git", return_value="docs/a.md\n"):
                    self.assertEqual(copertura_shell.controlla("origin/main"), 0)
                with mock.patch("tools.land_checks.git", return_value="tools/x.sh\n"), mock.patch.object(copertura_shell, "misura", return_value={}), \
                        mock.patch("tools.land_checks.added_lines", return_value={"tools/x.sh": {3: "echo"}}), \
                        mock.patch.object(copertura_shell, "percentuale", return_value=(50.0, [3, 4])):
                    self.assertEqual(copertura_shell.controlla("origin/main"), 1)
                with mock.patch("tools.land_checks.git", return_value="tools/x.sh\n"), mock.patch.object(copertura_shell, "misura", return_value={}), \
                        mock.patch("tools.land_checks.added_lines", return_value={}), mock.patch.object(copertura_shell, "percentuale", return_value=(100.0, [])):
                    self.assertEqual(copertura_shell.controlla("origin/main"), 0)

    def test_come_script(self):
        with mock.patch.object(sys, "argv", ["x", "--controlla", "a b"]), self.assertRaises(SystemExit) as uscita, redirect_stdout(io.StringIO()):
            runpy.run_module("tools.copertura_shell", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class TestHookRegressioniComeScript(unittest.TestCase):
    def test_main_del_hook(self):
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"hook_event_name": "PreToolUse", "tool_input": {"command": "ls"}}))), \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_path(str(RADICE / "tools" / "hooks" / "rete_regressioni.py"), run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
