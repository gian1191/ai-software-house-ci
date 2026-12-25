"""G47: i controlli di qualità non dicono «superati» quando git non è riuscito a dire cosa è cambiato.

Se git esce con un errore, non parte o riceve un argomento rifiutato, i controlli non hanno guardato
niente: il lavoro deve uscire «NON superati: non riesco a leggere i cambi», con uscita 1, mai 0.
Ogni prova si costruisce il suo progetto in una cartella provvisoria: non dipende dal .git di chi la lancia.
"""
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from tools import land_checks

AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
FRASE = "Controlli di qualità NON superati: non riesco a leggere i cambi"


def run(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **AMBIENTE_GIT})


class GitNonRispondeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        run(self.root, "init", "-q", "-b", "main")
        (self.root / "vecchio.py").write_text("x = 1\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "base")
        run(self.root, "checkout", "-q", "-b", "tema")
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def lancia(self, base: str = "main") -> tuple[int, str]:
        out = StringIO()
        with redirect_stdout(out):
            code = land_checks.main(base)
        return code, out.getvalue()

    def cambia(self, nome: str, testo: str) -> None:
        (self.root / nome).write_text(testo)
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "tema")

    def test_git_che_esce_con_128_ferma_il_lavoro(self):
        self.cambia("nuovo.py", "print(nome_inesistente)\n")
        rotto = subprocess.CompletedProcess(["git"], 128, stdout="", stderr="fatal: not a git repository\n")
        with mock.patch.object(land_checks.workspace, "lancia_git", return_value=rotto):
            code, out = self.lancia()
        self.assertEqual(code, 1, out)
        self.assertIn(FRASE, out)
        self.assertIn("not a git repository", out)
        self.assertNotIn("superati su", out)
        self.assertNotIn("nessun file modificato", out)

    def test_git_che_non_parte_ferma_il_lavoro(self):
        with mock.patch.object(land_checks.subprocess, "run", side_effect=OSError("git non trovato")):
            code, out = self.lancia()
        self.assertEqual(code, 1, out)
        self.assertIn(FRASE, out)
        self.assertIn("git non trovato", out)

    def test_ramo_base_che_non_esiste_ferma_il_lavoro(self):
        self.cambia("nuovo.py", "x = 2\n")
        code, out = self.lancia("ramo-che-non-esiste")
        self.assertEqual(code, 1, out)
        self.assertIn(FRASE, out)
        self.assertIn("git diff", out)

    def test_argomento_rifiutato_ferma_il_lavoro(self):
        self.cambia("nuovo.py", "x = 2\n")
        code, out = self.lancia("ma in")
        self.assertEqual(code, 1, out)
        self.assertIn(FRASE, out)
        self.assertIn("argomento rifiutato", out)

    def test_git_rifiuta_l_argomento_senza_lanciare_niente(self):
        with mock.patch.object(land_checks.subprocess, "run") as lanciato:
            with self.assertRaises(land_checks.GitNonLeggibile):
                land_checks.git("diff", "a;b")
        lanciato.assert_not_called()

    def test_git_che_risponde_vuoto_non_e_un_errore(self):
        self.assertEqual(land_checks.git("diff", "--name-only", "main...HEAD"), "")

    def test_progetto_vero_senza_cambi_resta_come_oggi(self):
        code, out = self.lancia()
        self.assertEqual(code, 0, out)
        self.assertIn("Controlli di qualità: nessun file modificato.", out)

    def test_errore_vero_con_git_a_posto_resta_rosso(self):
        self.cambia("nuovo.py", "import re\nP = re.compile(r'(x+)+y')\n")
        code, out = self.lancia()
        self.assertEqual(code, 1, out)
        self.assertIn("nuovo.py:2", out)
        self.assertNotIn(FRASE, out)

    def test_i_messaggi_dei_commit_si_leggono_davvero(self):
        (self.root / "nuovo.py").write_text("x = 3\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "Corregge il conto")
        code, out = self.lancia()
        self.assertEqual(code, 1, out)
        self.assertIn("correzione senza prova in tests/: Corregge il conto", out)
        self.assertNotIn(FRASE, out)


if __name__ == "__main__":
    unittest.main()
