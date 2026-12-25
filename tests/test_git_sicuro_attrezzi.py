"""G38 e K96b: gli attrezzi chiamano git su un lavoro con le stesse difese della casa (B86).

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
from tools import (copertura_righe_nuove, file_vietati, land_checks, qa_tools, sonar_copertura, sovrapposizioni, test_mirati,
                   unione_giudizio, workspace)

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
    def osserva_git(self, senza_chiavi: bool = True):
        """Dentro il blocco ogni «git» passa dal testimone; all'uscita si controlla come è stato chiamato.

        senza_chiavi=False per i comandi di rete: quelli tengono l'ambiente della casa (COMANDI_GIT_DI_RETE)."""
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
            if senza_chiavi:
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


class TestAttrezziVicinoAiProgetti(LavoroConSpie):
    """K96b: i quattro attrezzi che lavorano più vicino a un progetto di altri. Fanno quello che facevano, con le difese."""

    def test_file_vietati(self):
        (self.lavoro / "tools" / "conto.py").write_text("x = 5\n", encoding="utf-8")
        with self.osserva_git():
            self.assertEqual(file_vietati.ripristina_vietati(self.lavoro, "Non toccare tools/conto.py", "HEAD"), ["tools/conto.py"])
        self.assertEqual((self.lavoro / "tools" / "conto.py").read_text(encoding="utf-8"), "x = 1\ny = 2\n")
        self.assert_spia_ferma()

    def test_land_checks(self):
        with contextlib.chdir(self.lavoro), self.osserva_git():
            self.assertEqual(land_checks.added_lines(self.partenza), {"tools/conto.py": {1: "x = 1", 2: "y = 2"}})
            self.assertEqual(land_checks.fogli_attributi_cambiati(self.partenza), [])
            self.assertIn("Unione PR 9", land_checks.git("log", "--format=%B%x00", f"{self.partenza}..HEAD"))
        self.assert_spia_ferma()

    def test_land_checks_se_il_comando_e_troppo_lungo_non_passa(self):
        with contextlib.chdir(self.lavoro), mock.patch.object(workspace, "lancia_git", side_effect=workspace.GitTroppoLungo("troppo lungo")):
            with self.assertRaisesRegex(land_checks.GitNonLeggibile, "git log, git non parte: troppo lungo"):
                land_checks.git("log")

    def test_sovrapposizioni(self):
        tema = self.progetto / "work" / "tema"
        _git(self.progetto, "worktree", "add", "-q", "-b", "ai/tema", str(tema), "main")
        (tema / "a.py").write_text("x = 9\n", encoding="utf-8")
        (tema / "nuovo.py").write_text("x = 9\n", encoding="utf-8")
        self.spia.unlink(missing_ok=True)
        with self.osserva_git():
            self.assertEqual(sovrapposizioni.temi(self.progetto, "main"), {"tema tema": ("ai/tema", {"a.py", "nuovo.py"})})
        self.assert_spia_ferma()

    def test_sovrapposizioni_se_git_non_parte_l_avviso_tace(self):
        for errore in (workspace.WorkspaceError("troppi fogli"), OSError("git non c'è"), subprocess.TimeoutExpired("git", 60)):
            with self.subTest(type(errore)), mock.patch.object(workspace, "lancia_git", side_effect=errore):
                self.assertEqual(sovrapposizioni._git(self.lavoro, "status"), "")
        with mock.patch.object(workspace, "lancia_git", return_value=subprocess.CompletedProcess([], 128, "a metà", "")):
            self.assertEqual(sovrapposizioni._git(self.lavoro, "status"), "")

    def test_il_deposito_di_github(self):
        """Dove si pubblica lo dice `origin`, anche se è scritto con un indirizzo abbreviato nella configurazione del computer."""
        personale = self.base / "gitconfig"
        personale.write_text('[url "https://github.com/"]\n\tinsteadOf = gh:\n', encoding="utf-8")
        contesto = qa_tools.ToolContext(project_path=self.progetto)
        with mock.patch.object(qa_tools, "github_token", return_value="t"), mock.patch("github.Github") as github:
            github.return_value.get_repo.side_effect = lambda nome: mock.Mock(full_name=nome)
            with self.assertRaisesRegex(RuntimeError, "Repository GitHub non trovato"):  # `origin` non c'è
                qa_tools._github_repo(contesto)
            for indirizzo in ("git@" "github.com:io/p.git", "https://github.com/io/p", "gh:io/p"):
                with self.subTest(indirizzo):
                    _git(self.progetto, "config", "remote.origin.url", indirizzo)
                    with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(personale)}), self.osserva_git(senza_chiavi=False):
                        self.assertEqual(qa_tools._github_repo(contesto).full_name, "io/p")
                    shutil.rmtree(self.base / "testimone")
        self.assert_spia_ferma()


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
