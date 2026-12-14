"""G17: quanto è severo il controllo dei tipi lo decide la casa (tools/mypy_casa.ini), non un file del lavoro.

Git vero, repo finto: il lavoro porta un file di impostazioni di mypy che dice «ignora gli errori» e una riga nuova
con un errore di tipo. Il controllo deve fermarlo lo stesso e mostrare l'errore.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import land_checks

QUI = Path(__file__).resolve().parents[1]
ERRORE_DI_TIPO = 'numero: int = "non sono un numero"\n'
IMPOSTAZIONI_MORBIDE = {
    "mypy.ini": "[mypy]\nignore_errors = True\n",
    "setup.cfg": "[mypy]\nignore_errors = True\n",
    "pyproject.toml": "[tool.mypy]\nignore_errors = true\n",
}


def _git(cartella: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cartella), *args], capture_output=True, text=True, check=True).stdout


@unittest.skipUnless(importlib.util.find_spec("mypy"), "mypy non installato")
class TipiConLeImpostazioniDellaCasa(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g17-mypy-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def repo_con(self, impostazioni: str) -> Path:
        repo = self.tmp / impostazioni.replace(".", "-")
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(repo)], check=True)
        for chiave, valore in (("user.email", "prova@example.invalid"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(repo, "config", chiave, valore)
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        (repo / impostazioni).write_text(IMPOSTAZIONI_MORBIDE[impostazioni], encoding="utf-8")
        (repo / "conto.py").write_text(ERRORE_DI_TIPO, encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "lavoro")
        return repo

    def test_impostazioni_del_lavoro_non_spengono_il_controllo(self):
        """Criterio di G17: con «ignore_errors» nelle impostazioni del lavoro l'errore di tipo ferma lo stesso."""
        for impostazioni in IMPOSTAZIONI_MORBIDE:
            with self.subTest(impostazioni=impostazioni):
                repo = self.repo_con(impostazioni)
                esito = subprocess.run([sys.executable, "-P", "-m", "tools.land_checks", "--repo", str(repo), "HEAD~1"],
                                       cwd=self.tmp, env={**os.environ, "PYTHONPATH": str(QUI)},
                                       capture_output=True, text=True, timeout=300, check=False)
                self.assertEqual(esito.returncode, 1, esito.stdout + esito.stderr)
                self.assertIn("conto.py:1", esito.stdout)
                self.assertIn("tipi: error: Incompatible types in assignment", esito.stdout)


class ImpostazioniDellaCasa(unittest.TestCase):
    def test_mypy_parte_con_il_file_della_casa(self):
        self.assertTrue(land_checks.MYPY_CASA.is_file())
        self.assertEqual(land_checks.MYPY_CASA, QUI / "tools" / "mypy_casa.ini")
        testo = land_checks.MYPY_CASA.read_text(encoding="utf-8")
        self.assertIn("ignore_missing_imports = True", testo)
        self.assertIn("follow_imports = silent", testo)
        self.assertNotIn("ignore_errors", testo)

    def test_senza_il_file_della_casa_si_ferma(self):
        """Se il file della casa manca, il controllo dei tipi non tace: è un problema che ferma."""
        with tempfile.TemporaryDirectory() as tmp:
            codice = Path(tmp) / "x.py"
            codice.write_text("x = 1\n", encoding="utf-8")
            mancante = Path(tmp) / "non-c-e" / "mypy_casa.ini"
            vuoto = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with mock.patch.object(land_checks, "MYPY_CASA", mancante), \
                    mock.patch("subprocess.run", return_value=vuoto) as lanciati:
                trovati = land_checks.tool_findings([str(codice)], {str(codice): {1: "x = 1"}})
        self.assertEqual(trovati, [(str(codice), 0, f"tipi: manca il file delle impostazioni della casa ({mancante})")])
        self.assertEqual(len(lanciati.call_args_list), 1)  # solo ruff: mypy senza le impostazioni della casa non parte


if __name__ == "__main__":
    unittest.main()
