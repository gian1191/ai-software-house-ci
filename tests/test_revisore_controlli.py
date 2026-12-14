"""Test per tools.revisore_controlli."""
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tools import revisore_controlli


def base_con_controlli(cartella: Path) -> None:
    """G27: la base ha tools/land_checks.py, da cui il Revisore fa la copia fidata dei controlli."""
    (cartella / "tools").mkdir(exist_ok=True)
    (cartella / "tools" / "__init__.py").write_text("")
    (cartella / "tools" / "land_checks.py").write_text("print('controlli della casa')\n")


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
        base_con_controlli(self.root)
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

        def fake_esegui(cmd, cartella, timeout=600, scorta=None):
            comandi_chiamati.append(cmd)
            if "tools.land_checks" in cmd:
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
        def fake_esegui(cmd, cartella, timeout=600, scorta=None):
            if "tools.land_checks" in cmd:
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
        def fake_esegui(cmd, cartella, timeout=600, scorta=None):
            if "tools.land_checks" in cmd:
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
        def fake_esegui(cmd, cartella, timeout=600, scorta=None):
            if "tools.land_checks" in cmd:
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
        base_con_controlli(root2)
        run(root2, "add", "-A")
        run(root2, "commit", "-qm", "base")
        run(root2, "update-ref", "refs/remotes/origin/main", "HEAD")
        run(root2, "checkout", "-q", "-b", "ai/prova")
        (root2 / "tools").mkdir(exist_ok=True)
        (root2 / "tools" / "z.py").write_text("print('solo tool')\n")
        run(root2, "add", "-A")
        run(root2, "commit", "-qm", "tema")

        def fake_esegui(cmd, cartella, timeout=600, scorta=None):
            if "tools.land_checks" in cmd:
                return 0, "Controlli di qualità superati su 1 file (stile, tipi, regole Sonar note)."
            return 0, ""

        testo = revisore_controlli.raccogli(
            str(root2), "prova", "Solo tool", esegui_comando=fake_esegui
        )
        self.assertIn("Prove automatiche toccate dal lavoro:\nnessuna", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

        tmp2.cleanup()


class RevisoreLeggeSonarTest(unittest.TestCase):
    """Il Revisore deve davvero leggere il voto di Sonar (ordine C82)."""

    def raccogli(self, tema, esito_sonar):
        def finto(cmd, cartella, timeout=600, scorta=None):
            if "tools.sonar_gate_condizioni" in cmd:
                return esito_sonar
            return 0, ""

        with tempfile.TemporaryDirectory() as radice:
            run(Path(radice), "init", "-q", "-b", "main")
            base_con_controlli(Path(radice))
            run(Path(radice), "add", "-A")
            run(Path(radice), "commit", "-qm", "base")
            run(Path(radice), "update-ref", "refs/remotes/origin/main", "HEAD")
            return revisore_controlli.raccogli(radice, tema, "x", esegui_comando=finto)

    def test_gate_superato_compare_nel_testo(self):
        testo = self.raccogli("pr-5", (0, "ok"))
        self.assertIn("Quality Gate Sonar della PR (tutte le condizioni):\nsuperato", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

    def test_gate_rosso_boccia(self):
        testo = self.raccogli("pr-5", (1, "new_security_rating: valore 5"))
        self.assertIn("NON superati", testo)
        self.assertFalse(revisore_controlli.tutto_ok(testo))

    def test_sonar_che_non_risponde_si_dice_ma_non_boccia(self):
        testo = self.raccogli("pr-5", (1, "Sonar non raggiungibile: rete giù"))
        self.assertIn("non letto", testo)
        self.assertTrue(revisore_controlli.tutto_ok(testo))

    def test_tema_che_non_e_una_richiesta_non_ha_la_sezione(self):
        self.assertNotIn("Quality Gate Sonar", self.raccogli("prova", (0, "ok")))


if __name__ == "__main__":
    unittest.main()
