"""Test per tools.revisore_controlli."""
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tools import revisore_controlli


def run(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        },
    )


class RevisoreControlliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        run(self.root, "init", "-q", "-b", "main")
        (self.root / "README.md").write_text("# Test\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "base")
        # Crea remote origin/main
        run(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        # Crea branch ai/prova con un file di prova
        run(self.root, "checkout", "-q", "-b", "ai/prova")
        (self.root / "tests").mkdir(exist_ok=True)
        (self.root / "tests" / "test_x.py").write_text("import unittest\n\nclass TestX(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
        (self.root / "tools").mkdir(exist_ok=True)
        (self.root / "tools" / "y.py").write_text("print('ciao')\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "tema")
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def test_file_di_prova_toccati_ritorna_lista(self):
        toccati = revisore_controlli.file_di_prova_toccati(str(self.root), "prova")
        self.assertEqual(toccati, ["tests/test_x.py"])

    def test_raccogli_con_comandi_che_passano(self):
        # Fake esegui_comando che simula land_checks ok e test ok
        comandi_chiamati = []

        def fake_esegui(cmd, cartella, timeout=600):
            comandi_chiamati.append(cmd)
            if cmd[:3] == [__import__("sys").executable, "-m", "tools.land_checks"]:
                return 0, "Controlli di qualità superati su 2 file (stile, tipi, regole Sonar note)."
            if cmd[:3] == [__import__("sys").executable, "-m", "unittest"]:
                return 0, "OK"
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(self.root), "prova", "Aggiungi feature X", esegui_comando=fake_esegui
        )
        self.assertIn("Richiesta originale:\nAggiungi feature X", testo)
        self.assertIn("Controlli di stile, tipi e regole (land_checks):\nsuperati", testo)
        self.assertIn("Prove automatiche toccate dal lavoro:\ntests/test_x.py: superata", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

    def test_raccogli_con_land_checks_fallito(self):
        def fake_esegui(cmd, cartella, timeout=600):
            if cmd[:3] == [__import__("sys").executable, "-m", "tools.land_checks"]:
                return 1, "Controlli di qualità NON superati: correggi queste righe nuove\n  a.py:5  stile: unused import"
            if cmd[:3] == [__import__("sys").executable, "-m", "unittest"]:
                return 0, "OK"
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(self.root), "prova", "Aggiungi feature X", esegui_comando=fake_esegui
        )
        self.assertIn("NON superati", testo)
        self.assertIn("stile: unused import", testo)
        self.assertFalse(revisore_controlli.tutto_ok(testo))

    def test_raccogli_con_prova_fallita(self):
        def fake_esegui(cmd, cartella, timeout=600):
            if cmd[:3] == [__import__("sys").executable, "-m", "tools.land_checks"]:
                return 0, "Controlli di qualità superati su 2 file (stile, tipi, regole Sonar note)."
            if cmd[:3] == [__import__("sys").executable, "-m", "unittest"]:
                return 1, "FAILED (failures=1)"
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(self.root), "prova", "Aggiungi feature X", esegui_comando=fake_esegui
        )
        self.assertIn("FALLITA", testo)
        self.assertIn("FAILED (failures=1)", testo)
        self.assertFalse(revisore_controlli.tutto_ok(testo))

    def test_raccogli_richiesta_vuota(self):
        def fake_esegui(cmd, cartella, timeout=600):
            if cmd[:3] == [__import__("sys").executable, "-m", "tools.land_checks"]:
                return 0, "Controlli di qualità superati su 2 file (stile, tipi, regole Sonar note)."
            if cmd[:3] == [__import__("sys").executable, "-m", "unittest"]:
                return 0, "OK"
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(self.root), "prova", "", esegui_comando=fake_esegui
        )
        self.assertIn("Richiesta originale:\nnon indicata", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

    def test_raccogli_senza_file_di_prova(self):
        # Crea un branch senza file di prova
        tmp2 = tempfile.TemporaryDirectory()
        root2 = Path(tmp2.name)
        run(root2, "init", "-q", "-b", "main")
        (root2 / "README.md").write_text("# Test\n")
        run(root2, "add", "-A")
        run(root2, "commit", "-qm", "base")
        run(root2, "update-ref", "refs/remotes/origin/main", "HEAD")
        run(root2, "checkout", "-q", "-b", "ai/prova")
        (root2 / "tools").mkdir(exist_ok=True)
        (root2 / "tools" / "z.py").write_text("print('solo tool')\n")
        run(root2, "add", "-A")
        run(root2, "commit", "-qm", "tema")

        def fake_esegui(cmd, cartella, timeout=600):
            if cmd[:3] == [__import__("sys").executable, "-m", "tools.land_checks"]:
                return 0, "Controlli di qualità superati su 1 file (stile, tipi, regole Sonar note)."
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(root2), "prova", "Solo tool", esegui_comando=fake_esegui
        )
        self.assertIn("Prove automatiche toccate dal lavoro:\nnessuna", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

        tmp2.cleanup()


if __name__ == "__main__":
    unittest.main()

