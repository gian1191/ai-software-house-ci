"""Modifiche ai file (blocchi SEARCH/REPLACE): lettura, applicazione ed errori (spostati da test_house.py senza cambiarli)."""

import os
import subprocess
import tempfile
import sys
import unittest
from unittest import mock
from pathlib import Path

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))
# Nei test la cascata fa un solo giro: niente attese tra un giro e l'altro.
os.environ["GATEWAY_RETRY_DELAYS"] = ""
os.environ["GATEWAY_PROVIDER_STATUS"] = "0"  # niente chiamate a FreeLLMAPI nei test

from tools import workspace  # noqa: E402


class EditsTest(unittest.TestCase):
    REPLY = (
        "Spiegazione.\n"
        "FILE: src/a.js\n<<<<<<< SEARCH\nconst x = 1;\n=======\nconst x = 2;\n>>>>>>> REPLACE\n"
        "FILE: `src/nuovo.js`\n```js\n<<<<<<< SEARCH\n=======\nexport {};\n>>>>>>> REPLACE\n```\n"
    )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src/a.js").write_text("const x = 1;   \nconsole.log(x);\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_and_apply(self):
        edits = workspace.parse_edits(self.REPLY)
        self.assertEqual([e.path for e in edits], ["src/a.js", "src/nuovo.js"])
        changed = workspace.apply_edits(self.root, edits, workspace.DEFAULT_PROTECTED)
        self.assertEqual(changed, ["src/a.js", "src/nuovo.js"])
        self.assertEqual((self.root / "src/a.js").read_text(), "const x = 2;\nconsole.log(x);\n")
        self.assertEqual((self.root / "src/nuovo.js").read_text(), "export {};\n")

    def test_all_or_nothing(self):
        edits = workspace.parse_edits(self.REPLY.replace("const x = 1;\n=", "non esiste\n="))
        with self.assertRaises(ValueError):
            workspace.apply_edits(self.root, edits, [])
        self.assertFalse((self.root / "src/nuovo.js").exists())

    def test_partial_applies_valid_blocks(self):
        edits = workspace.parse_edits(self.REPLY.replace("const x = 1;\n=", "non esiste\n="))
        changed, errors = workspace.apply_edits_partial(self.root, edits, [])
        self.assertEqual(changed, ["src/nuovo.js"])
        self.assertEqual(len(errors), 1)
        self.assertIn("non corrisponde", errors[0])
        self.assertEqual((self.root / "src/a.js").read_text(), "const x = 1;   \nconsole.log(x);\n")

    def test_different_indentation_is_accepted_and_reindented(self):
        (self.root / "src/b.py").write_text("def f():\n    if x:\n        return 1\n    return 2\n")
        edit = workspace.Edit("src/b.py", "if x:\n    return 1\n", "if x:\n    return 3\n")
        workspace.apply_edits(self.root, [edit], [])
        self.assertEqual((self.root / "src/b.py").read_text(),
                         "def f():\n    if x:\n        return 3\n    return 2\n")

    def test_nearly_identical_search_is_accepted(self):
        code = "def somma(a, b):\n    totale = a + b\n    log('somma calcolata')\n    return totale\n\n" \
               "def altro():\n    return 'qualcosa di diverso'\n"
        (self.root / "src/c.py").write_text(code)
        # Il modello ricorda male una stringa: le righe sono quasi uguali.
        search = "def somma(a, b):\n    totale = a + b\n    log('somma calcolata!')\n    return totale\n"
        edit = workspace.Edit("src/c.py", search, "def somma(a, b):\n    return a + b\n")
        workspace.apply_edits(self.root, [edit], [])
        self.assertTrue((self.root / "src/c.py").read_text().startswith("def somma(a, b):\n    return a + b\n\n"))

    def test_fuzzy_refuses_when_two_places_look_alike(self):
        block = "def f{n}():\n    a = 1\n    b = 2\n    return a + b\n\n"
        (self.root / "src/d.py").write_text(block.format(n=1) + block.format(n=2))
        edit = workspace.Edit("src/d.py", "def f():\n    a = 1\n    b = 2\n    return a + b\n", "x\n")
        with self.assertRaisesRegex(ValueError, "non corrisponde"):
            workspace.apply_edits(self.root, [edit], [])

    def test_badly_closed_block_is_rejected_not_written_into_the_code(self):
        reply = ("FILE: src/a.js\n<<<<<<< SEARCH\nconst x = 1;\n=======\nconst x = 2;\nREPLACE\n\n"
                 "FILE: src/a.js\n<<<<<<< SEARCH\nconsole.log(x);\n=======\nconsole.log(2);\n>>>>>>> REPLACE\n")
        rejected = []
        self.assertEqual(workspace.parse_edits(reply, rejected), [])
        self.assertIn("chiuso male", rejected[0])

    def test_git_helpers_for_dependencies_and_review(self):
        run = lambda *a: subprocess.run(a, cwd=self.root, check=True, capture_output=True)  # noqa: E731
        run("git", "init", "-q", "-b", "main")
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
        base = run("git", "rev-parse", "HEAD").stdout.decode().strip()
        tests_cfg = {"command": "/v/bin/python -m unittest", "install": None}
        self.assertIsNone(workspace.install_command(self.root, base, tests_cfg))
        (self.root / "requirements.txt").write_text("yt-dlp\n")
        (self.root / "src/grande.js").write_text("x\n" * 5000)
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "dip")
        # K40: la casa scarica da fuori (qui finta), il recinto installa dalla scorta senza rete.
        scorta = self.root.parent / "scorta"
        with mock.patch.object(workspace.scarico_pacchetti, "scarica", return_value=scorta):
            self.assertEqual(workspace.install_command(self.root, base, tests_cfg),
                             f"/v/bin/python -m pip install -q --isolated --no-index --find-links {scorta / 'pip'} "
                             f"--only-binary=:all: -r {scorta / 'fogli' / 'requirements.txt'}")
            a_mano = workspace.install_command(self.root, base, {**tests_cfg, "install": "make deps"})
        self.assertTrue(a_mano.endswith("; make deps"))
        self.assertIn("PIP_NO_INDEX=1", a_mano)
        review = workspace.review_diff(self.root, base, budget=500)
        self.assertIn("requirements.txt", review.split("```")[0])  # elenco completo in testa
        self.assertIn("+yt-dlp", review)
        self.assertIn("Non considerarli mancanti", review)
        self.assertNotIn("x\nx\nx", review)  # il file grande non entra a metà

    def test_static_problems_and_missing_tests(self):
        run = lambda *a: subprocess.run(a, cwd=self.root, check=True, capture_output=True)  # noqa: E731
        (self.root / "lib.py").write_text("def esiste():\n    return 1\n")
        run("git", "init", "-q", "-b", "main")
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
        base = run("git", "rev-parse", "HEAD").stdout.decode().strip()
        (self.root / "app.py").write_text("import lib\n\nlib.esiste()\nlib.inventata()\n")
        (self.root / "rotto.py").write_text("def f(:\n")
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "codice")
        problems = workspace.static_problems(self.root, base)
        self.assertEqual(len(problems), 2)
        self.assertIn("lib.inventata non esiste in lib.py", problems[0])
        self.assertIn("rotto.py:1: errore di sintassi", problems[1])
        self.assertTrue(workspace.missing_tests(self.root, base))
        (self.root / "tests").mkdir()
        (self.root / "tests/test_app.py").write_text("import unittest\n")
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "test")
        self.assertFalse(workspace.missing_tests(self.root, base))

    def test_cut_incomplete_block(self):
        whole = "FILE: a\n<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE\n"
        self.assertEqual(workspace.cut_incomplete_block(whole), (whole, False))
        text, cut = workspace.cut_incomplete_block(whole + "\nFILE: b\n<<<<<<< SEARCH\nz\n=====")
        self.assertTrue(cut)
        self.assertEqual(text.strip(), whole.strip())
        self.assertEqual(workspace.cut_incomplete_block(None), ("", False))

    def test_ambiguous_search(self):
        (self.root / "src/a.js").write_text("x\nx\n")
        with self.assertRaisesRegex(ValueError, "2 volte"):
            workspace.apply_edits(self.root, [workspace.Edit("src/a.js", "x\n", "y\n")], [])

    def test_protected_and_unsafe_paths(self):
        protected = workspace.DEFAULT_PROTECTED
        # Dal 7/12/2026 (ordine K01) niente eccezioni: ci.yml e sonar-project.properties sono protetti.
        self.assertIsNotNone(workspace.check_path(".github/workflows/ci.yml", protected))
        self.assertIsNotNone(workspace.check_path("sonar-project.properties", protected))
        # Gli altri file protetti restano bloccati.
        self.assertIsNotNone(workspace.check_path(".github/workflows/altro.yml", protected))
        self.assertIsNotNone(workspace.check_path("house-config.json", protected))
        self.assertIsNotNone(workspace.check_path(".git/config", protected))
        self.assertIsNotNone(workspace.check_path("../fuori.txt", protected))
        self.assertIsNotNone(workspace.check_path("/etc/passwd", protected))
        self.assertIsNone(workspace.check_path("src/a.js", protected))

    def test_percorso_in_eccezione_passa_anche_se_protetto(self):
        """Ordine S15: un percorso messo tra le eccezioni si può toccare; senza eccezione resta bloccato."""
        self.assertIsNotNone(workspace.check_path("tools/x.py", ["tools/*"]))
        with mock.patch.object(workspace, "ECCEZIONI_PROTETTI", frozenset({"tools/x.py"})):
            self.assertIsNone(workspace.check_path("tools/x.py", ["tools/*"]))


if __name__ == "__main__":
    unittest.main()
