"""G17: quanto è severo il controllo dei tipi lo decide la casa (tools/mypy_casa.ini), non un file del lavoro.

Git vero, repo finto: il lavoro porta un file di impostazioni di mypy che dice «ignora gli errori» e una riga nuova
con un errore di tipo. Il controllo deve fermarlo lo stesso e mostrare l'errore.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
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


# G45 (3): le righe sono costruite a pezzi, così questo file non ne porta una vera.
ZITTISCI_FILE = "# " + "mypy: ignore-errors\n"
ZITTISCI_CON_SPAZI = "  #mypy :  disable-error-code=assignment\n"
ZITTISCI_RIGA = "x: int = 'a'  # type: " + "ignore\n"


class TipiNonSiZittisconoDalCodice(unittest.TestCase):
    """G45 (3): una riga «# mypy:» nuova o un file .pyi nuovo fermano il lavoro; «# type: ignore» resta com'è.

    Git vero, repo finto; ruff e mypy non partono (qui conta solo il rilievo nuovo)."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="g45-tipi-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(self.repo)], check=True)
        for chiave, valore in (("user.email", "prova@example.invalid"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(self.repo, "config", chiave, valore)
        (self.repo / "vecchio.py").write_text(ZITTISCI_FILE + "A = 1\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")
        self.addCleanup(os.chdir, os.getcwd())
        pila = contextlib.ExitStack()
        self.addCleanup(pila.close)
        pila.enter_context(mock.patch.object(land_checks, "tool_findings", return_value=[]))

    def lavoro(self, file: dict[str, str]) -> tuple[int, str]:
        for nome, testo in file.items():
            (self.repo / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / nome).write_text(testo, encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "lavoro")
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = land_checks.main("--repo", str(self.repo), "HEAD~1")
        return codice, uscita.getvalue()

    def test_riga_mypy_nuova_in_cima_ferma(self):
        codice, testo = self.lavoro({"conto.py": ZITTISCI_FILE + "A = 1\n"})
        self.assertEqual(codice, 1, testo)
        self.assertIn("conto.py:1  tipi: il controllo non si zittisce dal codice", testo)

    def test_riga_mypy_con_spazi_strani_ferma(self):
        codice, testo = self.lavoro({"pacco/conto.py": "A = 1\n" + ZITTISCI_CON_SPAZI})
        self.assertEqual(codice, 1, testo)
        self.assertIn("pacco/conto.py:2  tipi: il controllo non si zittisce dal codice", testo)

    def test_riga_mypy_con_land_ok_ferma_lo_stesso(self):
        codice, testo = self.lavoro({"conto.py": ZITTISCI_FILE.rstrip("\n") + "  # " + land_checks.WAIVER + "\n"})
        self.assertEqual(codice, 1, testo)
        self.assertIn("conto.py:1  tipi: il controllo non si zittisce dal codice", testo)

    def test_riga_mypy_nuova_anche_nelle_prove_ferma(self):
        codice, testo = self.lavoro({"tests/test_x.py": ZITTISCI_FILE})
        self.assertEqual(codice, 1, testo)
        self.assertIn("tests/test_x.py:1  tipi: il controllo non si zittisce dal codice", testo)

    def test_file_pyi_nuovo_ferma(self):
        codice, testo = self.lavoro({"conto.pyi": "def f() -> int: ...\n"})
        self.assertEqual(codice, 1, testo)
        self.assertIn("conto.pyi:0  tipi: il controllo non si zittisce dal codice", testo)

    def test_file_pyi_nuovo_vuoto_ferma(self):
        """Un .pyi vuoto non ha righe nuove, ma basta da solo a spegnere il controllo del modulo accanto."""
        codice, testo = self.lavoro({"tools/conto.pyi": ""})
        self.assertEqual(codice, 1, testo)
        self.assertIn("tools/conto.pyi:0  tipi: il controllo non si zittisce dal codice", testo)

    def test_type_ignore_resta_come_oggi(self):
        codice, testo = self.lavoro({"conto.py": ZITTISCI_RIGA})
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("non si zittisce", testo)

    def test_riga_mypy_gia_nella_base_non_ferma(self):
        """Solo le righe nuove: «vecchio.py» ha la riga dalla base e il lavoro cambia solo un'altra riga."""
        codice, testo = self.lavoro({"vecchio.py": ZITTISCI_FILE + "A = 2\n"})
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("non si zittisce", testo)

    def test_file_pyi_gia_nella_base_cambiato_non_ferma(self):
        (self.repo / "vecchio.pyi").write_text("A: int\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base con pyi")
        codice, testo = self.lavoro({"vecchio.pyi": "A: int\nB: int\n"})
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("non si zittisce", testo)

    def test_file_rinominato_in_pyi_ferma(self):
        """Rinominare un .py in .pyi crea un .pyi nuovo: per git è un «rinominato», qui conta come nuovo (--no-renames)."""
        _git(self.repo, "mv", "vecchio.py", "vecchio.pyi")
        _git(self.repo, "commit", "-q", "-m", "lavoro")
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = land_checks.main("--repo", str(self.repo), "HEAD~1")
        testo = uscita.getvalue()
        self.assertEqual(codice, 1, testo)
        self.assertIn("vecchio.pyi:0  tipi: il controllo non si zittisce dal codice", testo)

    def test_riga_mypy_nuova_in_un_pyi_ferma(self):
        (self.repo / "altro.pyi").write_text("A: int\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base con pyi")
        codice, testo = self.lavoro({"altro.pyi": ZITTISCI_FILE + "A: int\n"})
        self.assertEqual(codice, 1, testo)
        self.assertIn("altro.pyi:1  tipi: il controllo non si zittisce dal codice", testo)

    def test_la_scritta_mypy_dentro_un_testo_non_ferma(self):
        codice, testo = self.lavoro({"conto.py": "X = '" + ZITTISCI_FILE.rstrip("\n") + "'\n"})
        self.assertEqual(codice, 0, testo)


if __name__ == "__main__":
    unittest.main()
