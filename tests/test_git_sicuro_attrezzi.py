"""G38: quattro attrezzi chiamano git su un lavoro con le stesse difese della casa (B86).

Git vero, in una cartella provvisoria. Per ogni attrezzo si guardano due cose, tutte e due con git vero:
  - il programma-spia nascosto nel lavoro non parte;
  - git viene chiamato con le difese accese e senza le chiavi della casa. Lo racconta un «testimone»: un piccolo
    programma di nome git, messo davanti a quello vero, che scrive come è stato chiamato e poi gli passa la parola.
Il testimone serve perché alcuni comandi di git (per esempio il confronto fra due salvataggi, solo nomi) non lanciano
la spia nemmeno senza difese: da soli non direbbero se l'attrezzo è protetto.
"""
from __future__ import annotations

import contextlib
import io
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_git_annidato import CHIAVE_FINTA, Cantiere, _git, _premessa_possibile
from tools import copertura_righe_nuove, sonar_copertura, test_mirati, unione_giudizio, workspace

RAMO = "ai/lavoro"
DIFESE = ("core.fsmonitor=", f"core.hooksPath={os.devnull}", "diff.ignoreSubmodules=all")


class LavoroConSpie(Cantiere):
    """Un lavoro già salvato, con dentro due depositi nascosti e i ganci: tutto porta allo stesso programma-spia."""

    def setUp(self):
        super().setUp()
        (self.lavoro / "tools").mkdir()
        (self.lavoro / "tools" / "conto.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
        self.deposito_nascosto("tests/dati0")
        self.deposito_nascosto("tests/dati1", filtro=True)
        _git(self.lavoro, "add", "-A")
        _git(self.lavoro, "commit", "-q", "-m", f"Unione PR 9 ({RAMO})")
        _git(self.lavoro, "branch", "ai/pr-9")
        _git(self.lavoro, "update-ref", "refs/remotes/origin/main", self.partenza)
        _git(self.lavoro, "update-ref", f"refs/remotes/origin/{RAMO}", "HEAD")
        comune = Path(_git(self.lavoro, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        gancio = comune / "hooks" / "post-index-change"  # parte ogni volta che git scrive un indice
        gancio.parent.mkdir(exist_ok=True)
        gancio.write_text(self.programma_spia(), encoding="utf-8")
        gancio.chmod(0o755)
        _git(self.lavoro, "config", "core.fsmonitor", str(self.attrezzo))
        self.spia.unlink(missing_ok=True)
        ramo_base = mock.patch.dict(os.environ, {"RAMO_BASE": "main"})
        ramo_base.start()
        self.addCleanup(ramo_base.stop)

    @contextlib.contextmanager
    def osserva_git(self):
        """Dentro il blocco ogni «git» passa dal testimone; all'uscita si controlla come è stato chiamato."""
        cartella = self.base / "testimone"
        cartella.mkdir()
        registro = self.base / "chiamate.txt"
        (cartella / "git").write_text(
            f"#!/bin/sh\nprintf '%s|%s\\n' \"$CHIAVE_DELLA_CASA\" \"$*\" >> {shlex.quote(str(registro))}\n"
            f"exec {shlex.quote(shutil.which('git') or 'git')} \"$@\"\n", encoding="utf-8")
        (cartella / "git").chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": f"{cartella}{os.pathsep}{os.environ['PATH']}"}):
            yield
        chiamate = registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
        self.assertTrue(chiamate, "l'attrezzo non ha chiamato git: la prova non dice niente")
        for chiamata in chiamate:
            self.assertNotIn(CHIAVE_FINTA, chiamata, "git ha ricevuto le chiavi della casa")
            for difesa in DIFESE:
                self.assertIn(difesa, chiamata, "git chiamato senza le difese della casa")

    def assert_spia_ferma(self):
        self.assertFalse(self.spia.exists(), "il programma nascosto nel lavoro è stato eseguito")


class TestAttrezzi(LavoroConSpie):
    def test_premessa_senza_difese_la_spia_parte(self):
        _premessa_possibile(self, "fsmonitor")
        subprocess.run(["git", "status", "--porcelain"], cwd=self.lavoro, capture_output=True)
        self.assertTrue(self.spia.exists(), "premessa: senza difese git esegue il programma nascosto")

    def test_test_mirati(self):
        with self.osserva_git():
            self.assertEqual(test_mirati.file_cambiati(self.lavoro, self.partenza), ["tools/conto.py"])
        self.assert_spia_ferma()

    def test_copertura_righe_nuove(self):
        (self.lavoro / "tools" / "conto.py").write_text("x = 1\ny = 3\n", encoding="utf-8")  # non ancora salvato
        with contextlib.chdir(self.lavoro), self.osserva_git():
            diff = copertura_righe_nuove.diff_rispetto(self.partenza)
        self.assertEqual(copertura_righe_nuove.righe_nuove(diff), {"tools/conto.py": {1, 2}})
        self.assertIn("+y = 3", diff)
        self.assert_spia_ferma()

    def test_unione_giudizio(self):
        uscita = io.StringIO()
        with self.osserva_git(), contextlib.redirect_stdout(uscita):
            self.assertEqual(unione_giudizio.main(["9", RAMO], cartella=str(self.lavoro)), 0)
            giudizio = unione_giudizio.giudizio_richiesta(str(self.lavoro), "pr-9", "")
        self.assertIn("permessa", uscita.getvalue())
        self.assertEqual(giudizio, (False, "non unito: lavoro vuoto, il lavoro non cambia nessun file (PR 9)"))
        self.assert_spia_ferma()

    def test_sonar_copertura(self):
        copia = self.base / "copia"
        copia.mkdir()
        with self.osserva_git():
            self.assertEqual(sonar_copertura.righe_da_coprire(self.lavoro, self.partenza), {"tools/conto.py": {1, 2}})
            sonar_copertura._estrai(self.lavoro, "HEAD", copia)
            # I due depositi nascosti sono voci del salvataggio ma non file: nella copia non ci sono, e lo si dice.
            self.assertEqual(sonar_copertura._mancanti(self.lavoro, "HEAD", copia), ["tests/dati0", "tests/dati1"])
        self.assertEqual((copia / "tools" / "conto.py").read_text(encoding="utf-8"), "x = 1\ny = 2\n")
        self.assert_spia_ferma()

    def test_sonar_copertura_legge_il_commit_di_sviluppo_con_le_difese(self):
        _git(self.lavoro, "update-ref", "refs/remotes/origin/sviluppo", self.partenza)
        self.spia.unlink(missing_ok=True)
        with contextlib.chdir(self.lavoro), self.osserva_git(), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(sonar_copertura, "motivo_promozione", return_value=None) as motivo:
            self.assertEqual(sonar_copertura.main(["promozione"]), 0)
        motivo.assert_called_once_with(self.partenza)
        self.assert_spia_ferma()

    def test_l_indice_del_lavoro_non_cambia_quando_si_fa_la_copia(self):
        prima = _git(self.lavoro, "write-tree")
        with tempfile.TemporaryDirectory() as copia:
            sonar_copertura._estrai(self.lavoro, self.partenza, Path(copia))
            self.assertEqual([p.name for p in Path(copia).iterdir()], ["a.py"])
        self.assertEqual(_git(self.lavoro, "write-tree"), prima)


class TestVociInPiu(LavoroConSpie):
    def test_si_aggiunge_solo_quello_che_si_chiede(self):
        """`voci` aggiunge una variabile per git senza riaprire la porta a quelle che c'erano fuori."""
        with mock.patch.dict(os.environ, {"GIT_INDEX_FILE": "/non/questo", "GIT_DIR": "/nemmeno/questo"}):
            ambiente = workspace.lancia_git(self.lavoro, "-c", "alias.ambiente=!env", "ambiente", text=True,
                                            voci={"GIT_INDEX_FILE": str(self.base / "indice")}).stdout
        self.assertIn(f"GIT_INDEX_FILE={self.base / 'indice'}", ambiente)
        self.assertNotIn("/nemmeno/questo", ambiente)
        self.assertNotIn(CHIAVE_FINTA, ambiente)


if __name__ == "__main__":
    unittest.main()
