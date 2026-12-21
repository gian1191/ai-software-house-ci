"""G25: il comando delle sessioni prova il lavoro come lo prova la pubblicazione (copia nella cartella provvisoria).

Git vero, progetto finto: una prova verde nel progetto ma rossa quando il progetto sta sotto la cartella provvisoria
di sistema deve fermare il lavoro prima di chiedere l'unione, con il nome della prova.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_verifica

AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

PROVA_DEL_POSTO = """import tempfile
import unittest
from pathlib import Path


class Posto(unittest.TestCase):
    def test_fuori_dalla_provvisoria(self):
        provvisoria = Path(tempfile.gettempdir()).resolve()
        self.assertFalse(Path(__file__).resolve().is_relative_to(provvisoria))
"""

PROVA_BUONA = """import unittest


class Buona(unittest.TestCase):
    def test_sempre_verde(self):
        self.assertTrue(True)
"""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **AMBIENTE_GIT}).stdout


def senza_coda(cmd, *a, **k):
    """Come tools.load_guard con LOAD_GUARD_OFF=1: il comando dopo «--» parte subito (il progetto finto non ha
    load_guard, e una coda vera dentro una suite già in coda aspetterebbe sé stessa)."""
    if "tools.load_guard" in cmd:
        cmd = cmd[cmd.index("--") + 1:]
    return subprocess.run(cmd, *a, **k)


class ComandoComeLaPubblicazione(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        self.scrivi("tests/__init__.py", "")
        self.scrivi("tests/test_base.py", PROVA_BUONA)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        git(self.repo, "branch", "base")  # come origin/main: il lavoro va avanti dopo

    def scrivi(self, nome: str, testo: str) -> None:
        (self.repo / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / nome).write_text(testo, encoding="utf-8")

    def lavoro(self, nome: str, testo: str) -> None:
        self.scrivi(nome, testo)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "lavoro")

    def comando(self, *argomenti: str) -> tuple[int, str]:
        with contextlib.chdir(self.repo), contextlib.redirect_stdout(io.StringIO()) as uscita:
            esito = promozione_verifica.main(["prova", *argomenti, "--main", "base"], esegui=senza_coda)
        return esito, uscita.getvalue()

    def test_la_prova_del_posto_e_verde_nel_progetto(self):
        # la stessa prova, lanciata nel progetto con la provvisoria altrove, passa: è rossa solo nella copia
        self.lavoro("tests/test_posto.py", PROVA_DEL_POSTO)
        altrove = tempfile.TemporaryDirectory()
        self.addCleanup(altrove.cleanup)
        prova = subprocess.run([sys.executable, "-m", "unittest", "tests.test_posto"], cwd=self.repo,
                               env={**os.environ, "TMPDIR": altrove.name}, capture_output=True, text=True)
        self.assertEqual(prova.returncode, 0, prova.stderr)

    def test_una_prova_rossa_solo_nella_copia_ferma_il_lavoro_e_si_nomina(self):
        self.lavoro("tests/test_posto.py", PROVA_DEL_POSTO)
        esito, uscita = self.comando()
        self.assertEqual(esito, 1, uscita)
        self.assertIn("test_fuori_dalla_provvisoria", uscita)
        self.assertIn("tests.test_posto", uscita)
        self.assertIn("fallirebbe quando la casa pubblica", uscita)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "", "il progetto non si tocca")

    def test_senza_quella_prova_e_verde(self):
        self.lavoro("tests/test_buona.py", PROVA_BUONA)
        esito, uscita = self.comando()
        self.assertEqual(esito, 0, uscita)
        self.assertIn("come la pubblicazione: verde", uscita)

    def test_vale_anche_un_albero_dato(self):
        self.lavoro("tests/test_posto.py", PROVA_DEL_POSTO)
        prima = git(self.repo, "rev-parse", "HEAD~1^{tree}").strip()
        self.assertEqual(self.comando(prima)[0], 0)
        self.assertEqual(self.comando("HEAD")[0], 1)

    def test_conta_anche_il_lavoro_salvato_nell_indice(self):
        self.scrivi("tests/test_posto.py", PROVA_DEL_POSTO)
        git(self.repo, "add", "-A")
        self.assertEqual(self.comando()[0], 1)


class AlberoDelLavoro(unittest.TestCase):
    def test_se_l_indice_non_si_scrive_si_usa_head(self):
        risposte = iter([subprocess.CompletedProcess([], 128, "", "conflitto"),
                         subprocess.CompletedProcess([], 0, "abc\n", "")])
        self.assertEqual(promozione_verifica.albero_del_lavoro(None, lambda *a, **k: next(risposte)), "abc")

    def test_senza_albero_non_si_prova(self):
        esegui = mock.Mock(return_value=subprocess.CompletedProcess([], 128, "", "non è un progetto git"))
        motivo = promozione_verifica.come_la_pubblicazione(esegui=esegui)
        self.assertIn("non trovo i file del lavoro", motivo)
        self.assertEqual(esegui.call_count, 2)


class NomiDellaProva(unittest.TestCase):
    def test_nomi_rossi(self):
        testo = "x\nFAIL: test_a (tests.test_x.A.test_a)\n----\nERROR: test_b (tests.test_y.B.test_b)\nRan 2 tests\n"
        self.assertEqual(promozione_verifica.prove_rosse(testo),
                         ["test_a (tests.test_x.A.test_a)", "test_b (tests.test_y.B.test_b)"])

    def test_motivo_senza_nomi(self):
        with mock.patch.object(promozione_verifica, "verifica", return_value="il codice non si legge"):
            motivo = promozione_verifica.come_la_pubblicazione(albero="abc")
        self.assertEqual(motivo, "il codice non si legge: fallirebbe quando la casa pubblica")

    def test_uso_sbagliato(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            promozione_verifica.main([])
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
