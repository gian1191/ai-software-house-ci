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
from tools import (archivio_lavoro, consegne_sessione, controlli_qui, copertura_righe_nuove, doc_obbligatoria, file_nuovo_sessione,
                   file_vietati, land_checks, project_config, pulizia_sessioni_archivia, qa_tools, ricrea_cartella_lavoro,
                   sintassi_rotta, sonar_copertura, sovrapposizioni, test_mirati, tetto_runs, unione_giudizio, visual_office,
                   workspace)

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


class TestUltimeParti(LavoroConSpie):
    """K96g: le undici parti rimaste. Con le difese accese un progetto normale riceve le risposte di prima."""

    def no_di_git(self, *solo: str):
        """Dentro il blocco git dice di no (a tutto, o solo ai comandi scritti qui)."""
        vero = workspace.lancia_git

        def lancia(cartella, *args, **opzioni):
            if not solo or set(solo) & set(args):
                return subprocess.CompletedProcess(args, 128, *(("", "no") if opzioni.get("text") else (b"", b"no")))
            return vero(cartella, *args, **opzioni)
        return mock.patch.object(workspace, "lancia_git", side_effect=lancia)

    def manda_avanti(self, nome: str) -> None:
        """Un salvataggio in più dentro un deposito di una sottocartella."""
        _git(self.lavoro / nome, "commit", "-q", "--allow-empty", "-m", "avanti")

    def salva_i_depositi(self) -> None:
        """Il file cambiato dentro uno dei due depositi torna com'era."""
        (self.lavoro / "tests/dati1/f.txt").write_text("1\n", encoding="utf-8")
        _git(self.lavoro / "tests/dati1", "config", "--remove-section", "filter.spia")

    def chiede_di_non_dirlo(self) -> None:
        """Il progetto chiede a git di non dire niente di quei depositi: qui serve saperlo lo stesso."""
        (self.progetto / ".gitmodules").write_text("".join(
            f'[submodule "{n}"]\n\tpath = tests/dati{n}\n\turl = ./{n}\n\tignore = all\n' for n in (0, 1)), encoding="utf-8")

    def test_sintassi_rotta(self):
        conto, nuovo = self.lavoro / "tools" / "conto.py", self.lavoro / "nuovo.py"
        for file in (conto, nuovo):
            file.write_text("x = (\n", encoding="utf-8")
        percorsi = ["tools/conto.py", "nuovo.py", "../fuori.py", "non-c-e.py"]
        with self.osserva_git():
            self.assertEqual(sintassi_rotta.azzera(self.lavoro, percorsi, "HEAD"), ["tools/conto.py", "nuovo.py"])
        self.assertEqual(conto.read_text(encoding="utf-8"), "x = 1\ny = 2\n")
        self.assertFalse(nuovo.exists(), "non c'era: si toglie")
        self.assert_spia_ferma()

    def test_sintassi_rotta_se_git_non_sa_rispondere_non_toglie_niente(self):
        conto = self.lavoro / "tools" / "conto.py"
        self.assertEqual(sintassi_rotta.azzera(self.lavoro, ["tools/conto.py"], "origin/non-c-e"), [])
        for comando in ((), ("checkout",)):
            with self.subTest(comando), self.no_di_git(*comando):
                self.assertEqual(sintassi_rotta.azzera(self.lavoro, ["tools/conto.py"], "HEAD"), [])
        self.assertTrue(conto.is_file())

    def test_ricrea_cartella_lavoro(self):
        nuova = self.base / "s2"
        with self.osserva_git():
            self.assertEqual(ricrea_cartella_lavoro.ricrea(self.progetto, nuova, "ai/pr-9"), "ricreata")
            self.assertEqual(ricrea_cartella_lavoro.ricrea(self.progetto, nuova, "ai/pr-9"), "presente")
            self.assertEqual(ricrea_cartella_lavoro.ricrea(self.progetto, self.base / "s3", "ai/non-c-e"), "ramo mancante")
        self.assertTrue((nuova / "tools" / "conto.py").is_file())
        self.assert_spia_ferma()

    def test_archivio_lavoro(self):
        cima = self.cima()
        (self.lavoro / "nuovo.txt").write_text("non salvato\n", encoding="utf-8")
        copia, errore = archivio_lavoro.fotografa(self.progetto, self.lavoro, cima)
        self.assertEqual((copia, "altro repository" in errore), ("", True), "in uno dei due c'è un file cambiato: la copia lo perderebbe")
        self.assert_spia_ferma()
        self.salva_i_depositi()
        self.spia.unlink(missing_ok=True)
        with self.osserva_git(), mock.patch.object(workspace, "lancia_git", side_effect=workspace.lancia_git) as chiamate:
            copia, errore = archivio_lavoro.fotografa(self.progetto, self.lavoro, cima)
        aggiunte = [chiamata.args[1:] for chiamata in chiamate.call_args_list if "add" in chiamata.args]
        self.assertEqual([sorted(voce for voce in args if voce.startswith(":(")) for args in aggiunte],
                         [[f":(exclude,literal)tests/dati{n}" for n in (0, 1)]], "nei due depositi «git add» non entra")
        # Prima della domanda qui sotto: quella è di git senza difese, che leggendo l'indice può far partire la spia da solo.
        self.assert_spia_ferma()
        self.assertEqual(errore, "")
        self.assertEqual(_git(self.progetto, "diff-tree", "-r", "--name-status", cima, copia), "A\tnuovo.txt\n",
                         "i due depositi fermi al loro posto restano com'erano")

    def test_archivio_lavoro_con_un_deposito_che_non_sa_copiare(self):
        cima, altro = self.cima(), ("", "nella cartella c'è un altro repository git, che non so copiare")
        self.salva_i_depositi()
        self.chiede_di_non_dirlo()
        _git(self.lavoro, "rm", "-q", "--cached", "tests/dati1")
        _git(self.lavoro, "commit", "-q", "-m", "senza dati1")
        senza = self.cima()
        self.spia.unlink(missing_ok=True)
        self.assertEqual(archivio_lavoro.fotografa(self.progetto, self.lavoro, senza), altro)
        self.assert_spia_ferma()
        nuovo = self.deposito_nascosto("tests/dati2", filtro=True)
        self.spia.unlink(missing_ok=True)
        with self.osserva_git():
            self.assertEqual(archivio_lavoro.fotografa(self.progetto, self.lavoro, cima), altro)
        self.assert_spia_ferma()
        shutil.rmtree(nuovo)
        self.manda_avanti("tests/dati0")
        self.spia.unlink(missing_ok=True)
        self.assertEqual(archivio_lavoro.fotografa(self.progetto, self.lavoro, cima), altro, "è andato avanti: la copia lo perderebbe")
        self.assert_spia_ferma()

    def test_pulizia_sessioni_archivia(self):
        """Nella patch di un ramo c'è anche un deposito andato avanti: senza, rimessa sulla base non darebbe lo stesso lavoro."""
        cwd, cima = self.progetto, self.cima()
        self.chiede_di_non_dirlo()
        for riga in ("sviluppo", "main"):
            _git(cwd, "update-ref", f"refs/remotes/origin/{riga}", "main")
        with self.osserva_git():
            self.assertEqual(pulizia_sessioni_archivia._salva_patch(cwd, "s1", cima), "")
            self.assertEqual(pulizia_sessioni_archivia._leggi_ramo(cwd, f"origin/{RAMO}")("tools/conto.py"), "x = 1\ny = 2\n")
        patch = (cwd / "runs/pulizia-archivio-patch/s1.patch").read_text(encoding="utf-8")
        self.assertIn("+y = 2", patch)
        self.assertEqual(patch.count("+Subproject commit"), 2)
        self.assert_spia_ferma()

    def test_consegne_sessione(self):
        with self.osserva_git():
            self.assertEqual(consegne_sessione._get_branch_from_worktree(self.lavoro), "ai-house/s1")
        self.assert_spia_ferma()

    def test_file_nuovo_sessione(self):
        with self.osserva_git():
            nuovi = [creato for percorso, base in (("tools/conto.py", self.partenza), ("a.py", self.partenza), ("a.py", "non-c-e"))
                     if (creato := file_nuovo_sessione.creato_dalla_sessione(self.lavoro, percorso, base))]
        self.assertEqual(nuovi, [True], "nuovo è solo il primo; se git non sa dire com'era la base, un file non è nuovo")
        self.assert_spia_ferma()

    def test_doc_obbligatoria(self):
        with self.osserva_git():
            self.assertEqual(doc_obbligatoria._git(["diff", "--name-only", f"{self.partenza}...HEAD", "--", "tools"], str(self.lavoro)),
                             "tools/conto.py\n")
            self.assertIsNone(doc_obbligatoria._git(["log", "non-c-e"], str(self.lavoro)))
        self.assert_spia_ferma()
        with contextlib.chdir(self.lavoro):
            self.assertEqual(doc_obbligatoria._git(["rev-parse", "HEAD"]), self.cima() + "\n", "senza cartella vale quella di adesso")
        with mock.patch.object(workspace, "lancia_git", side_effect=workspace.GitTroppoLungo("troppo lungo")):
            self.assertIsNone(doc_obbligatoria._git(["log"], str(self.lavoro)))

    def test_visual_office(self):
        cima = self.cima()
        with self.osserva_git():
            visto = visual_office._diff_info(str(self.lavoro), self.partenza, cima)
        self.assertEqual([file["path"] for file in visto["files"]], ["tests/dati0", "tests/dati1", "tools/conto.py"])
        self.assertIn("+y = 2", visto["diff"])
        self.assertEqual(visto["diff"].count("+Subproject commit"), 2)
        self.assertEqual(visual_office._git(str(self.lavoro / "non-c-e"), "status"), "")
        self.assert_spia_ferma()

    def test_tutto_salvato(self):
        with self.osserva_git():
            self.assertFalse(workspace.tutto_salvato(self.lavoro), "in un deposito di una sottocartella c'è un file cambiato")
        self.assert_spia_ferma()
        self.salva_i_depositi()
        self.assertTrue(workspace.tutto_salvato(self.lavoro))
        self.assertTrue(tetto_runs.worktree_senza_perdite(self.lavoro, self.progetto))
        for comando in ("status", "-s"):  # «-s»: l'elenco dei file con il loro modo
            with self.subTest(comando), self.no_di_git(comando):
                self.assertFalse(workspace.tutto_salvato(self.lavoro), "git non sa dirlo: non è un sì")
        with mock.patch.object(workspace, "lancia_git", side_effect=OSError("git non parte")):
            self.assertFalse(workspace.tutto_salvato(self.lavoro))
            self.assertFalse(tetto_runs.worktree_senza_perdite(self.lavoro, self.progetto))
            self.assertEqual(tetto_runs._git(self.lavoro, "status").returncode, 127)
        (self.lavoro / "nuovo.txt").write_text("x\n", encoding="utf-8")
        self.assertFalse(workspace.tutto_salvato(self.lavoro))
        _git(self.lavoro, "config", "status.showUntrackedFiles", "no")
        self.assertFalse(workspace.tutto_salvato(self.lavoro), "il progetto chiede di non dirlo: qui serve saperlo lo stesso")

    def test_tutto_salvato_con_il_deposito_di_una_sottocartella_rotto(self):
        """Con un «.git» che non vale git risponde per il deposito di sopra: non è un sì, e non si gira in tondo."""
        sotto = self.lavoro / "tests/dati1"
        shutil.rmtree(sotto / ".git")
        (sotto / ".git").mkdir()
        self.assertFalse(workspace.tutto_salvato(self.lavoro))

    def test_l_indirizzo_su_github(self):
        """Anche se è scritto con un nome abbreviato, che sta nella configurazione del computer e non in quella del progetto."""
        personale = self.base / "gitconfig"
        personale.write_text('[url "https://github.com/"]\n\tinsteadOf = gh:\n', encoding="utf-8")
        for indirizzo in ("git@" "github.com:io/p.git", "https://github.com/io/p", "gh:io/p"):
            with self.subTest(indirizzo), mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(personale)}):
                _git(self.progetto, "config", "remote.origin.url", indirizzo)
                with self.osserva_git(senza_chiavi=False):
                    self.assertEqual((project_config.github_repo(self.progetto), controlli_qui._repo(self.progetto)), ("io/p", "io/p"))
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
