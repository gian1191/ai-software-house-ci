"""Prove di project_config: comandi dedotti dai file del progetto, ricerca su Sonar, riga di comando."""
import io
import json
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import project_config as pc


class ComandiTest(unittest.TestCase):
    def progetto(self, **file):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name)
        for nome, testo in file.items():
            percorso = radice / nome.replace("__", "/")
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo)
        return radice

    def test_node_scelta_del_gestore(self):
        for lock, atteso in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("bun.lock", "bun"), (None, "npm")):
            radice = self.progetto(**({lock: ""} if lock else {}))
            self.assertEqual(pc._node_runner(radice), atteso)

    def test_node_comandi_e_ripieghi(self):
        radice = self.progetto(**{"package.json": json.dumps({"scripts": {"test": "x", "lint": "y"}})})
        self.assertEqual(pc.commands(radice), {"test": "npm test", "lint": "npm run lint"})
        radice = self.progetto(**{"package.json": json.dumps({"scripts": {"verifica": "x"}}), "eslint.config.js": "", "tsconfig.json": "{}",
                                  "pnpm-lock.yaml": ""})
        self.assertEqual(pc.commands(radice), {"test": "pnpm run verifica", "lint": "npx eslint .", "typecheck": "npx tsc --noEmit"})

    def test_python_test_unittest_e_pytest(self):
        radice = self.progetto(**{"requirements.txt": "requests", "tests__test_a.py": ""})
        self.assertEqual(pc.commands(radice)["test"], "python -m unittest discover -s tests")
        radice = self.progetto(**{"requirements.txt": "pytest", "test__test_a.py": ""})
        self.assertEqual(pc.commands(radice)["test"], "python -m pytest")
        radice = self.progetto(**{"setup.py": "", "test_a.py": ""})
        self.assertEqual(pc.commands(radice)["test"], "python -m unittest discover -p 'test_*.py'")
        radice = self.progetto(**{"requirements.txt": "pytest", "test_a.py": ""})
        self.assertEqual(pc.commands(radice)["test"], "python -m pytest")

    def test_python_lint_e_typecheck(self):
        radice = self.progetto(**{"pyproject.toml": "[tool.ruff]\n[tool.mypy]\n"})
        self.assertEqual(pc.commands(radice), {"lint": "ruff check .", "typecheck": "mypy ."})
        radice = self.progetto(**{"pyproject.toml": "[tool.x]\n", ".flake8": "", "pyrightconfig.json": "{}"})
        self.assertEqual(pc.commands(radice), {"lint": "flake8", "typecheck": "pyright"})

    def test_go_rust_e_make(self):
        self.assertEqual(pc.commands(self.progetto(**{"go.mod": ""}))["test"], "go test ./...")
        self.assertEqual(pc.commands(self.progetto(**{"Cargo.toml": ""}))["test"], "cargo test")
        radice = self.progetto(**{"Makefile": "test:\n\techo\nlint:\n\techo\n"})
        self.assertEqual(pc.commands(radice), {"test": "make test", "lint": "make lint"})
        self.assertEqual(pc.commands(self.progetto()), {})

    def test_descrizione_dal_readme(self):
        radice = self.progetto(**{"README.md": "# Titolo\n\n![img](x)\n\nUn bel progetto\nsu due righe.\n"})
        self.assertEqual(pc._readme_description(radice), "Un bel progetto su due righe.")
        self.assertEqual(pc._readme_description(self.progetto()), "")

    def test_file_mancanti_sono_vuoti(self):
        self.assertEqual(pc._safe_read(Path("/non/esiste")), "")


class GitTest(unittest.TestCase):
    def test_git_errori(self):
        with mock.patch.object(pc.subprocess, "run", side_effect=OSError):
            self.assertEqual(pc._git(Path("."), "status"), "")
        with mock.patch.object(pc.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "x", "")):
            self.assertEqual(pc._git(Path("."), "status"), "")

    def test_ramo_base(self):
        def finto(risposte):
            return lambda project, *args: risposte.get(args[0], "")
        with mock.patch.object(pc, "_git", side_effect=lambda p, *a: "origin/main\norigin/sviluppo\n" if a[0] == "branch" and a[1] == "-r" else ""):
            self.assertEqual(pc.base_branch(Path(".")), "sviluppo")
        with mock.patch.object(pc, "_git", side_effect=lambda p, *a: {"branch": "origin/main", "symbolic-ref": "origin/main"}.get(a[0], "") if a[1:2] != ["--show-current"] else ""):
            self.assertEqual(pc.base_branch(Path(".")), "main")
        with mock.patch.object(pc, "_git", side_effect=lambda p, *a: "locale" if a[0] == "branch" and a[1] == "--show-current" else ""):
            self.assertEqual(pc.base_branch(Path(".")), "locale")


class Risposta:
    def __init__(self, dati, stato=200):
        self.dati, self.status = dati, stato

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.dati).encode()


class SonarTest(unittest.TestCase):
    def test_get_senza_token_o_con_rete_giu(self):
        with mock.patch.dict(pc.os.environ, {}, clear=False):
            pc.os.environ.pop("SONAR_TOKEN", None)
            self.assertIsNone(pc._sonar_get("x", {}))
        with mock.patch.dict(pc.os.environ, {"SONAR_TOKEN": "t"}):
            with mock.patch.object(pc.urllib.request, "urlopen", return_value=Risposta({"ok": 1})) as apri:
                self.assertEqual(pc._sonar_get("x", {"a": 1}), {"ok": 1})
            self.assertIn("/api/x?a=1", apri.call_args[0][0].full_url)
            with mock.patch.object(pc.urllib.request, "urlopen", return_value=Risposta({}, 500)):
                self.assertIsNone(pc._sonar_get("x", {}))
            with mock.patch.object(pc.urllib.request, "urlopen", side_effect=urllib.error.URLError("giù")):
                self.assertIsNone(pc._sonar_get("x", {}))

    def test_chiave_dal_file_delle_proprieta(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sonar-project.properties").write_text("sonar.projectKey=la_chiave\n")
            self.assertEqual(pc.sonar_lookup(Path(d), None), ("la_chiave", None))
            self.assertEqual(pc.sonar_key(Path(d), None), "la_chiave")

    def test_senza_repo_e_senza_token(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("non ha un repository", pc.sonar_lookup(Path(d), None)[1])
            with mock.patch.dict(pc.os.environ, {}, clear=False):
                pc.os.environ.pop("SONAR_TOKEN", None)
                self.assertIn("SONAR_TOKEN manca", pc.sonar_lookup(Path(d), "me/x")[1])

    def test_ricerca_per_chiave_e_per_nome(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(pc.os.environ, {"SONAR_TOKEN": "t"}):
            with mock.patch.object(pc, "_sonar_get", return_value={"component": {}}):
                self.assertEqual(pc.sonar_lookup(Path(d), "Me/X"), ("Me_X", None))
            risposte = [None, None, {"components": [{"key": "ME_x"}]}]
            with mock.patch.object(pc, "_sonar_get", side_effect=risposte):
                self.assertEqual(pc.sonar_lookup(Path(d), "Me/x"), ("ME_x", None))
            with mock.patch.object(pc, "_sonar_get", return_value=None):
                self.assertIn("non è ancora su SonarCloud", pc.sonar_lookup(Path(d), "me/x")[1])


class RigaDiComandoTest(unittest.TestCase):
    CONFIG = {"project": {"name": "P", "description": "d"}, "tests": {"command": "pytest"},
              "checks": {"lint": "", "typecheck": "mypy"}, "github": {"repo": "me/p", "base_branch": "main"},
              "sonar": {"project_key": "k"}}

    def test_riassunto(self):
        testo = pc.summary(self.CONFIG)
        self.assertIn("Test: pytest", testo)
        self.assertIn("Lint: — (non trovato)", testo)

    def test_load_env(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d, "prova.env.txt")
            env.write_text("# commento\nexport PC_PROVA=\"valore\"\nsenza uguale\n")
            with mock.patch.dict(pc.os.environ, {}, clear=False):
                pc.os.environ.pop("PC_PROVA", None)
                pc._load_env(env)
                self.assertEqual(pc.os.environ["PC_PROVA"], "valore")

    def test_main(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(pc.sys, "argv", ["pc", d]), mock.patch.object(pc, "_load_env"), \
                    mock.patch.object(pc, "ensure_config", return_value=self.CONFIG), redirect_stdout(io.StringIO()) as out:
                pc.main()
            self.assertIn("Creato", out.getvalue())
            with mock.patch.object(pc.sys, "argv", ["pc", d]), mock.patch.object(pc, "_load_env"), \
                    mock.patch.object(pc, "ensure_config", return_value=None), redirect_stdout(io.StringIO()) as out:
                pc.main()
            self.assertIn("esiste già", out.getvalue())
        with mock.patch.object(pc.sys, "argv", ["pc", "/non/esiste"]), mock.patch.object(pc, "_load_env"):
            with self.assertRaises(SystemExit):
                pc.main()


if __name__ == "__main__":
    unittest.main()
