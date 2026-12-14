"""Le prove di regola girano sempre; chi controlla tutto il repository deve essere marcato."""
# prova-di-regola
import contextlib
import io
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import prove_di_regola, test_mirati

RADICE = Path(__file__).resolve().parent.parent
GUARDA_TUTTO = re.compile(r'\["grep"|"ls-files"|(?:RADICE|ROOT|REPO_ROOT|repo_root)\b[^\n]*\.rglob\(|HOOKS_DIR\.glob\(')


def finto_repo(cartella: str) -> Path:
    radice = Path(cartella)
    (radice / "tests").mkdir()
    (radice / "tests" / "test_regola.py").write_text(prove_di_regola.MARCA + "\n", encoding="utf-8")
    (radice / "tests" / "test_cosa.py").write_text("from tools import cosa\n", encoding="utf-8")
    return radice


class ProveDiRegolaTest(unittest.TestCase):
    def test_si_aggiungono_ai_test_mirati(self):
        with tempfile.TemporaryDirectory() as tmp:
            scelti = test_mirati.moduli_di_test(finto_repo(tmp), "tests", ["tools/cosa.py"])
        self.assertEqual(scelti, ["test_cosa", "test_regola"])

    def test_lancio(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = finto_repo(tmp)
            esito = subprocess.CompletedProcess([], 3)
            with mock.patch.object(Path, "cwd", return_value=radice), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(subprocess, "run", return_value=esito) as finto:
                self.assertEqual(prove_di_regola.main(), 3)
        self.assertEqual(finto.call_args.args[0][-1], "tests.test_regola")

    def test_senza_prove_marcate(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Path, "cwd", return_value=Path(tmp)), \
                mock.patch.object(sys, "argv", ["prove_di_regola"]), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(prove_di_regola.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)

    def test_chi_guarda_tutto_il_repository_e_marcato(self):
        marcate = set(prove_di_regola.moduli(RADICE))
        mancanti = [p.stem for p in (RADICE / "tests").glob("test_*.py")
                    if GUARDA_TUTTO.search(p.read_text(encoding="utf-8")) and p.stem not in marcate]
        self.assertEqual(mancanti, [], "aggiungi la riga «# prova-di-regola»")

    def test_il_land_le_lancia(self):
        # G17: il land passa la base, così l'elenco delle prove di regola lo decide anche la base
        self.assertIn("tools.prove_di_regola --base origin/$BASE", (RADICE / "tools" / "session_sync.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
