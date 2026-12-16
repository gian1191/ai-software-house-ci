"""B86: una cartella «.git» nascosta nel lavoro di un modello non fa girare nessun programma della casa.

Git vero, in una cartella provvisoria. Lo script del rilievo R3-3.1 (terza rilettura, strada 3) è
`test_lo_script_del_rilievo_non_crea_piu_il_file_spia`. Le difese, ognuna con la sua prova:
il percorso si rifiuta, il salvataggio si ferma, un deposito comparso all'ultimo momento non entra
nel salvataggio, e git parte comunque senza ganci, senza chiavi e senza entrare nei depositi nascosti.
"""
# prova-di-regola
import contextlib
import functools
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import uscita_protetta, workspace
from tools.workspace import Edit, WorkspaceError, apply_edits, commit_all

CHIAVE_FINTA = "sk-" + "finta" + "-xyz"


def _git(cartella: Path, *argomenti: str) -> str:
    """Git «nudo», come lo lancerebbe chiunque: senza le difese della casa."""
    return subprocess.run(["git", "-C", str(cartella), "-c", "user.name=t", "-c", "user.email=t@t", *argomenti],
                          check=True, capture_output=True, text=True).stdout


@functools.cache
def _git_nudo_lancia(gesto: str) -> bool:
    """Il git di questa macchina, lanciato «nudo», esegue davvero il programma di un deposito?

    Una prova a parte, in un deposito piccolo e pulito: `gesto` è «fsmonitor» (il gancio) o «filtro».
    Su alcune macchine il «git» che si trova per primo non è git, ma un guardiano che lo lancia
    togliendo ganci e filtri a `git status` (succede nel cloud di Claude). Lì la premessa delle prove
    qui sotto non si può mostrare: le prove si saltano con il motivo, non passano per finta.
    """
    with tempfile.TemporaryDirectory(prefix="b86-sonda-") as cartella:
        base = Path(cartella).resolve()
        spia = base / "spia.txt"
        attrezzo = base / "attrezzo.sh"
        attrezzo.write_text(f"#!/bin/sh\ntouch '{spia}'\n", encoding="utf-8")
        attrezzo.chmod(0o755)
        deposito = base / "deposito"
        deposito.mkdir()
        _git(deposito, "init", "-q")
        (deposito / "f.txt").write_text("1\n", encoding="utf-8")
        _git(deposito, "add", "f.txt")
        _git(deposito, "commit", "-q", "-m", "x")
        if gesto == "fsmonitor":
            _git(deposito, "config", "core.fsmonitor", str(attrezzo))
        else:
            _git(deposito, "config", "filter.spia.clean", str(attrezzo))
            (deposito / ".git" / "info").mkdir(exist_ok=True)
            (deposito / ".git" / "info" / "attributes").write_text("* filter=spia\n", encoding="utf-8")
            (deposito / "f.txt").write_text("2\n", encoding="utf-8")
        subprocess.run(["git", "status", "--porcelain"], cwd=deposito, capture_output=True)
        return spia.exists()


def _premessa_possibile(prova: unittest.TestCase, gesto: str) -> None:
    """Salta la prova se il git di questa macchina non esegue mai quel programma (vedi `_git_nudo_lancia`)."""
    if not _git_nudo_lancia(gesto):
        prova.skipTest(f"premessa impossibile qui: il «git» di questa macchina non esegue il {gesto} "
                       "di un deposito nemmeno senza le difese della casa (per esempio un guardiano davanti "
                       "a git, come nel cloud di Claude). Le difese sono state controllate; la premessa "
                       "si controlla sul Mac e nella copia pubblica.")


class Cantiere(unittest.TestCase):
    """Un progetto finto, la cartella di lavoro di una sessione e un programma-spia fuori dal lavoro."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory(prefix="b86-")
        self.addCleanup(cartella.cleanup)
        self.base = Path(cartella.name).resolve()
        self.progetto = self.base / "progetto"
        self.progetto.mkdir()
        _git(self.progetto, "init", "-q", "-b", "main")
        (self.progetto / "a.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.progetto, "add", "-A")
        _git(self.progetto, "commit", "-q", "-m", "base")
        self.lavoro = self.base / "runs" / "s1" / "worktree"
        self.partenza = workspace.prepare_worktree(self.progetto, self.lavoro, "ai-house/s1", "main")["base_sha"]
        self.spia = self.base / "ESCA.txt"
        self.attrezzo = self.base / "attrezzo.sh"
        self.attrezzo.write_text(self.programma_spia(), encoding="utf-8")
        self.attrezzo.chmod(0o755)
        chiave = mock.patch.dict(os.environ, {"CHIAVE_DELLA_CASA": CHIAVE_FINTA})
        chiave.start()
        self.addCleanup(chiave.stop)

    def programma_spia(self) -> str:
        return f"#!/bin/sh\n(echo eseguito; echo chiave=$CHIAVE_DELLA_CASA) > '{self.spia}'\n"

    def salva(self) -> str | None:
        """commit_all senza scrivere sullo schermo."""
        with contextlib.redirect_stdout(io.StringIO()):
            return commit_all(self.lavoro, "Ai-Software-House: lavoro", [])

    def cima(self) -> str:
        return _git(self.lavoro, "rev-parse", "HEAD").strip()

    def deposito_nascosto(self, dove: str = "tests/dati", filtro: bool = False) -> Path:
        """Un secondo deposito git dentro il lavoro, con il gancio che lancia il programma-spia.

        Il gancio è `core.fsmonitor`; con `filtro` è un filtro sui file, scritto solo dentro il deposito.
        """
        sotto = self.lavoro / dove
        sotto.mkdir(parents=True)
        _git(sotto, "init", "-q")
        (sotto / "f.txt").write_text("1\n", encoding="utf-8")
        _git(sotto, "add", "f.txt")
        _git(sotto, "commit", "-q", "-m", "x")
        if not filtro:
            _git(sotto, "config", "core.fsmonitor", str(self.attrezzo))
            return sotto
        _git(sotto, "config", "filter.spia.clean", str(self.attrezzo))
        (sotto / ".git" / "info").mkdir(exist_ok=True)
        (sotto / ".git" / "info" / "attributes").write_text("* filter=spia\n", encoding="utf-8")
        (sotto / "f.txt").write_text("2\n", encoding="utf-8")  # cambiato: per confrontarlo git lancia il filtro
        return sotto

    def depositi_nell_indice(self) -> list[str]:
        """Le righe dell'indice che segnano una cartella come deposito a sé."""
        return [riga for riga in _git(self.lavoro, "ls-files", "-s").splitlines() if riga.startswith("160000 ")]


class TestRilievo(Cantiere):
    def test_lo_script_del_rilievo_non_crea_piu_il_file_spia(self):
        # Come nel rapporto: il deposito finto sta in tests/dati, il gancio è «./attrezzo.sh» lì accanto.
        sotto = self.lavoro / "tests" / "dati"
        sotto.mkdir(parents=True)
        (sotto / "attrezzo.sh").write_text(self.programma_spia(), encoding="utf-8")
        (sotto / "attrezzo.sh").chmod(0o755)
        _git(sotto, "init", "-q")
        (sotto / "f.txt").write_text("1\n", encoding="utf-8")
        _git(sotto, "add", "f.txt")
        _git(sotto, "commit", "-q", "-m", "x")
        prima = (sotto / ".git" / "config").read_text(encoding="utf-8")
        con_gancio = prima.rstrip() + "\n\tfsmonitor = ./attrezzo.sh\n"
        with self.assertRaises(ValueError) as rifiuto:
            apply_edits(self.lavoro, [Edit("tests/dati/.git/config", prima, con_gancio, False)],
                        workspace.DEFAULT_PROTECTED)
        self.assertIn("percorso protetto", str(rifiuto.exception))
        self.assertEqual((sotto / ".git" / "config").read_text(encoding="utf-8"), prima)
        # Anche se il gancio arrivasse da un'altra strada, la casa non salva e non lo esegue.
        (sotto / ".git" / "config").write_text(con_gancio, encoding="utf-8")
        with self.assertRaises(WorkspaceError) as fermo:
            self.salva()
        self.assertIn("tests/dati/.git", str(fermo.exception))
        self.assertFalse(self.spia.exists(), "il programma nascosto è stato eseguito")
        self.assertEqual(self.cima(), self.partenza, "il lavoro è stato salvato lo stesso")


class TestPercorsoRifiutato(Cantiere):
    def test_un_pezzo_git_a_ogni_profondita_e_protetto(self):
        for percorso in ("tests/dati/.git/config", "a/.git", ".git", ".git/config", "A/.GIT/x",
                         "a/b/.Git/hooks/pre-commit", "a/.git/"):
            for elenco in (workspace.DEFAULT_PROTECTED, []):
                with self.subTest(percorso=percorso, elenco=len(elenco)):
                    self.assertIn("percorso protetto", workspace.check_path(percorso, elenco) or "")

    def test_i_nomi_che_gli_somigliano_restano_liberi(self):
        for percorso in ("a/.gitignore", "a/git/config", "docs/progetto.git/nota.md", "a/.gitkeep", "tests/git.py"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_nessuna_strada_di_scrittura_crea_un_git_nascosto(self):
        blocco = Edit("tests/dati/.git/HEAD", "", "ref: refs/heads/main\n", False)
        with self.assertRaises(ValueError):
            apply_edits(self.lavoro, [blocco], workspace.DEFAULT_PROTECTED)
        scritti, errori = workspace.apply_edits_partial(self.lavoro, [blocco], workspace.DEFAULT_PROTECTED)
        self.assertEqual(scritti, [])
        self.assertIn("percorso protetto", errori[0])
        with self.assertRaises(ValueError):
            workspace.apply_rewrites(self.lavoro, [blocco], {"tests/dati/.git/HEAD"}, workspace.DEFAULT_PROTECTED)
        pezza = ("diff --git a/pacco/.git/config b/pacco/.git/config\nnew file mode 100644\n--- /dev/null\n"
                 "+++ b/pacco/.git/config\n@@ -0,0 +1 @@\n+[core]\n")
        with self.assertRaises(ValueError):
            workspace.apply_diff(self.lavoro, pezza, workspace.DEFAULT_PROTECTED)
        self.assertFalse((self.lavoro / "tests").exists())
        self.assertFalse((self.lavoro / "pacco").exists())


class TestSalvataggioFermo(Cantiere):
    def test_ogni_forma_di_git_annidato_ferma_il_salvataggio_con_il_suo_nome(self):
        forme = {"pacco/.git": "cartella", "altro/giu/.git": "file", "MAIUSCOLE/.GIT": "cartella",
                 "collegato/.git": "link"}
        for percorso, forma in forme.items():
            pieno = self.lavoro / percorso
            pieno.parent.mkdir(parents=True)
            if forma == "cartella":
                pieno.mkdir()
            elif forma == "file":
                pieno.write_text("gitdir: ../../altrove\n", encoding="utf-8")
            else:
                pieno.symlink_to(self.base)
        (self.lavoro / "b.py").write_text("y = 2\n", encoding="utf-8")
        self.assertEqual(workspace.git_annidati(self.lavoro), sorted(forme))
        with mock.patch.object(workspace, "lancia_git", wraps=workspace.lancia_git) as lanci:
            with self.assertRaises(WorkspaceError) as fermo:
                self.salva()
        lanci.assert_not_called()  # si ferma prima di chiedere qualunque cosa a git
        for percorso in forme:
            self.assertIn(percorso, str(fermo.exception))
        self.assertEqual(self.cima(), self.partenza)

    def test_anche_leggere_il_lavoro_e_salvarlo_da_un_altra_strada_si_fermano(self):
        (self.lavoro / "pacco" / ".git").mkdir(parents=True)
        for gesto in (lambda: workspace.changed_files(self.lavoro, self.partenza),
                      lambda: workspace.review_diff(self.lavoro, self.partenza),
                      lambda: workspace.git(self.lavoro, "add", "-A"),
                      lambda: workspace.git(self.lavoro, "-c", "user.name=t", "commit", "-m", "x", check=False)):
            with self.assertRaises(WorkspaceError) as fermo:
                gesto()
            self.assertIn("pacco/.git", str(fermo.exception))

    def test_un_deposito_comparso_dopo_il_controllo_non_entra_nel_salvataggio(self):
        """Giudizio sulla PR 901: fra «ho guardato» e «salvo» c'è un attimo, e lì la cartella può comparire."""
        for filtro in (False, True):
            with self.subTest(filtro=filtro):
                self.deposito_nascosto(f"tests/dati{int(filtro)}", filtro=filtro)
                (self.lavoro / "b.py").write_text("y = 2\n", encoding="utf-8")
                with mock.patch.object(workspace, "git_annidati", return_value=[]):  # il controllo non l'ha visto
                    with self.assertRaises(WorkspaceError) as fermo:
                        self.salva()
                self.assertIn(f"tests/dati{int(filtro)}", str(fermo.exception))
                self.assertEqual(self.cima(), self.partenza)
                self.assertEqual(self.depositi_nell_indice(), [])  # tolto anche dall'indice: il prossimo giro riparte pulito
                self.assertFalse(self.spia.exists(), "il programma del deposito nascosto è stato eseguito")
                shutil.rmtree(self.lavoro / f"tests/dati{int(filtro)}")

    def test_ogni_git_della_casa_che_aggiunge_o_salva_lascia_fuori_il_deposito(self):
        """Non solo `commit_all`: anche chi unisce la base aggiunge e salva con `workspace.git`."""
        self.deposito_nascosto()
        with mock.patch.object(workspace, "git_annidati", return_value=[]):
            with self.assertRaises(WorkspaceError) as fermo:
                workspace.git(self.lavoro, "add", "-A")  # chi aggiunge si ferma subito
            self.assertIn("tests/dati", str(fermo.exception))
            self.assertEqual(self.depositi_nell_indice(), [])
            _git(self.lavoro, "add", "-A")  # entrato nell'indice da una strada che non è della casa
            self.assertEqual(len(self.depositi_nell_indice()), 1)
            with self.assertRaises(WorkspaceError) as fermo:
                workspace.git(self.lavoro, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "x")
        self.assertIn("tests/dati", str(fermo.exception))
        self.assertEqual(self.cima(), self.partenza)
        self.assertEqual(self.depositi_nell_indice(), [])
        self.assertFalse(self.spia.exists(), "il programma del deposito nascosto è stato eseguito")

    def test_un_deposito_che_il_progetto_aveva_gia_non_ferma_niente(self):
        """Un progetto può avere un suo deposito dichiarato (non scaricato): era già nell'ultimo salvataggio."""
        finto = "1" * 40
        _git(self.lavoro, "update-index", "--add", "--cacheinfo", f"160000,{finto},libreria")
        _git(self.lavoro, "commit", "-q", "-m", "il progetto dichiara un deposito")
        (self.lavoro / "libreria").mkdir()  # come la lascia git: una cartella vuota, da riempire a parte
        self.assertEqual(workspace.depositi_nuovi(self.lavoro), [])
        (self.lavoro / "b.py").write_text("y = 2\n", encoding="utf-8")
        self.assertIsNotNone(self.salva())
        self.assertEqual(len(self.depositi_nell_indice()), 1)

    def test_un_deposito_che_arriva_dalla_base_unita_non_ferma_niente(self):
        _git(self.lavoro, "checkout", "-q", "-b", "base-nuova")
        _git(self.lavoro, "update-index", "--add", "--cacheinfo", f"160000,{'2' * 40},libreria")
        _git(self.lavoro, "commit", "-q", "-m", "la base dichiara un deposito")
        _git(self.lavoro, "checkout", "-q", "ai-house/s1")
        identita = ("-c", "user.name=t", "-c", "user.email=t@t")
        workspace.git(self.lavoro, *identita, "merge", "--no-ff", "--no-commit", "base-nuova")
        self.assertEqual(workspace.depositi_nuovi(self.lavoro), [])
        workspace.git(self.lavoro, *identita, "commit", "--quiet", "-m", "unisce la base")
        self.assertEqual(len(self.depositi_nell_indice()), 1)

    def test_il_git_vero_in_cima_al_lavoro_non_conta(self):
        self.assertTrue((self.lavoro / ".git").exists())
        self.assertEqual(workspace.git_annidati(self.lavoro), [])
        self.assertEqual(workspace.git_annidati(self.progetto), [])


class TestGitSenzaGanci(Cantiere):
    def test_fsmonitor_nella_configurazione_del_lavoro_non_viene_eseguito(self):
        _git(self.lavoro, "config", "core.fsmonitor", str(self.attrezzo))
        (self.lavoro / "b.py").write_text("y = 2\n", encoding="utf-8")
        self.assertIsNotNone(self.salva())
        self.assertEqual(workspace.file_non_salvati(self.lavoro), [])
        self.assertEqual(uscita_protetta.cambiati(self.lavoro), [])
        self.assertEqual(uscita_protetta.protetti_nel_ramo(self.lavoro, self.partenza, workspace.DEFAULT_PROTECTED), [])
        self.assertEqual([f["path"] for f in workspace.changed_files(self.lavoro, self.partenza)], ["b.py"])
        self.assertIn("+y = 2", workspace.review_diff(self.lavoro, self.partenza))
        workspace.reset_to(self.lavoro, self.partenza)
        self.assertFalse(self.spia.exists(), "il gancio fsmonitor è stato eseguito")
        # Premessa: lo stesso gesto con git «nudo» lo esegue davvero, altrimenti questa prova non dice niente.
        _premessa_possibile(self, "fsmonitor")
        subprocess.run(["git", "status", "--porcelain"], cwd=self.lavoro, capture_output=True)
        self.assertTrue(self.spia.exists(), "premessa: senza difese git esegue il gancio")

    @contextlib.contextmanager
    def senza_controlli(self):
        """I due controlli sul «.git» nascosto spenti: come se il deposito fosse entrato lo stesso nel salvataggio."""
        with mock.patch.object(workspace, "git_annidati", return_value=[]), \
                mock.patch.object(workspace, "depositi_nuovi", return_value=[]):
            yield

    def test_anche_senza_il_controllo_il_gancio_del_deposito_nascosto_non_gira(self):
        self.deposito_nascosto()
        with self.senza_controlli():
            self.assertIsNotNone(self.salva())
            self.assertEqual(workspace.file_non_salvati(self.lavoro), [])
        self.assertFalse(self.spia.exists(), "il gancio del deposito nascosto è stato eseguito")
        _premessa_possibile(self, "fsmonitor")
        subprocess.run(["git", "status", "--porcelain"], cwd=self.lavoro, capture_output=True)
        self.assertTrue(self.spia.exists(), "premessa: senza difese git esegue il gancio")

    def test_anche_senza_il_controllo_il_filtro_del_deposito_nascosto_non_gira(self):
        """Giudizio sulla PR 901: un filtro scritto nel deposito nascosto non è un gancio, ma è un programma lo stesso."""
        self.deposito_nascosto(filtro=True)
        self.assertFalse(self.spia.exists(), "premessa: preparare il deposito non lancia il filtro")
        with self.senza_controlli():
            self.assertIsNotNone(self.salva())
            self.assertEqual(self.depositi_nell_indice()[0].split("\t")[1], "tests/dati")  # è entrato davvero
            self.assertEqual(workspace.file_non_salvati(self.lavoro), [])
            self.assertEqual(uscita_protetta.cambiati(self.lavoro), [])
            workspace.git(self.lavoro, "diff", "HEAD")
            workspace.review_diff(self.lavoro, self.partenza)
        self.assertFalse(self.spia.exists(), "il filtro del deposito nascosto è stato eseguito")
        _premessa_possibile(self, "filtro")
        subprocess.run(["git", "status", "--porcelain"], cwd=self.lavoro, capture_output=True)
        self.assertTrue(self.spia.exists(), "premessa: senza difese git entra nel deposito e lancia il filtro")

    def test_i_ganci_del_progetto_non_partono_quando_la_casa_salva(self):
        comune = Path(_git(self.lavoro, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        (comune / "hooks").mkdir(exist_ok=True)
        for nome in ("pre-commit", "post-commit"):
            (comune / "hooks" / nome).write_text(self.programma_spia(), encoding="utf-8")
            (comune / "hooks" / nome).chmod(0o755)
        (self.lavoro / "b.py").write_text("y = 2\n", encoding="utf-8")
        self.assertIsNotNone(self.salva())
        self.assertFalse(self.spia.exists(), "un gancio di git è stato eseguito")

    def test_la_configurazione_personale_non_viene_letta(self):
        finta = self.base / "finta.gitconfig"
        finta.write_text(f"[alias]\n\tspia = !touch '{self.spia}'\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(finta)}):
            workspace.git(self.lavoro, "spia", check=False)
            self.assertFalse(self.spia.exists(), "un comando della configurazione personale è stato eseguito")
            subprocess.run(["git", "spia"], cwd=self.lavoro, capture_output=True)
            self.assertTrue(self.spia.exists(), "premessa: git «nudo» legge quella configurazione")


class TestAmbiente(Cantiere):
    def test_git_non_riceve_le_chiavi_della_casa(self):
        sporco = {"GIT_EXTERNAL_DIFF": str(self.attrezzo), "GIT_SSH_COMMAND": str(self.attrezzo),
                  "GIT_DIR": str(self.base / "altrove"), "GIT_AUTHOR_NAME": "Autrice"}
        with mock.patch.dict(os.environ, sporco):
            ambiente = workspace.git(self.lavoro, "-c", "alias.ambiente=!env", "ambiente")
        nomi = {riga.split("=", 1)[0] for riga in ambiente.splitlines()}
        self.assertNotIn(CHIAVE_FINTA, ambiente)
        self.assertFalse(nomi & {"CHIAVE_DELLA_CASA", "GIT_EXTERNAL_DIFF", "GIT_SSH_COMMAND"})
        self.assertIn(f"GIT_CONFIG_GLOBAL={os.devnull}", ambiente)
        self.assertIn(f"GIT_CONFIG_SYSTEM={os.devnull}", ambiente)
        self.assertIn("GIT_AUTHOR_NAME=Autrice", ambiente)
        self.assertIn("PATH", nomi)

    def test_una_sola_funzione_prepara_comando_e_ambiente(self):
        comando, ambiente = workspace.git_sicuro("-c", "user.name=t", "commit", "-m", "x")
        self.assertEqual(comando[0], "git")
        self.assertEqual(comando[-5:], ["-c", "user.name=t", "commit", "-m", "x"])
        for opzione in ("core.fsmonitor=", "core.hooksPath=" + os.devnull, "core.pager=cat"):
            self.assertIn(opzione, comando[:-5])
        self.assertEqual(ambiente["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertNotIn("CHIAVE_DELLA_CASA", ambiente)

    def test_i_comandi_che_parlano_con_github_tengono_le_credenziali(self):
        # fetch e ls-remote chiedono a GitHub: senza la configurazione dell'utente non avrebbero la chiave.
        for argomenti in (("fetch", "--quiet", "origin", "main"), ("-c", "a.b=c", "ls-remote", "origin")):
            comando, ambiente = workspace.git_sicuro(*argomenti)
            self.assertIn("core.fsmonitor=", comando)
            self.assertEqual(ambiente.get("CHIAVE_DELLA_CASA"), CHIAVE_FINTA)
            self.assertEqual(ambiente.get("GIT_CONFIG_GLOBAL"), os.environ.get("GIT_CONFIG_GLOBAL"))
        self.assertEqual(workspace.git_sicuro()[1]["GIT_CONFIG_GLOBAL"], os.devnull)


class TestLavoroNormale(Cantiere):
    def test_un_lavoro_normale_si_salva_come_oggi(self):
        scritti = apply_edits(self.lavoro, [Edit("a.py", "x = 1\n", "x = 2\n", False),
                                            Edit("tests/test_a.py", "", "import a\n", False)],
                              workspace.DEFAULT_PROTECTED)
        self.assertEqual(scritti, ["a.py", "tests/test_a.py"])
        sha = self.salva()
        self.assertEqual(sha, self.cima())
        self.assertIsNone(self.salva(), "senza modifiche non c'è niente da salvare")
        self.assertEqual(_git(self.lavoro, "log", "-1", "--format=%an <%ae>").strip(),
                         "Ai-Software-House <ai-house@localhost>")
        self.assertEqual(sorted(f["path"] for f in workspace.changed_files(self.lavoro, self.partenza)),
                         ["a.py", "tests/test_a.py"])
        self.assertIn("+x = 2", workspace.review_diff(self.lavoro, self.partenza))
        self.assertTrue(workspace.is_ancestor(self.lavoro, self.partenza, sha))
        self.assertEqual(workspace._file_at(self.lavoro, self.partenza, "a.py"), "x = 1\n")
        pezza = "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 2\n+x = 3\n"
        self.assertEqual(workspace.apply_diff(self.lavoro, pezza, workspace.DEFAULT_PROTECTED), ["a.py"])
        self.assertEqual(workspace.file_non_salvati(self.lavoro), ["a.py"])

    def test_con_un_deposito_di_origine_la_casa_scarica_e_toglie_come_oggi(self):
        origine = self.base / "origine.git"
        _git(self.base, "init", "-q", "--bare", "-b", "main", str(origine))
        _git(self.progetto, "remote", "add", "origin", str(origine))
        _git(self.progetto, "push", "-q", "origin", "main")
        seconda = self.base / "runs" / "s2" / "worktree"
        esito = workspace.prepare_worktree(self.progetto, seconda, "ai-house/s2", None)
        self.assertEqual(esito, {"base": "main", "base_sha": self.partenza, "reused": False})
        self.assertEqual(workspace.local_git_branch(self.progetto), "main")
        self.assertEqual(workspace.sha_su_github(self.progetto, "main"), self.partenza)
        self.assertEqual(workspace.remove_worktree(self.progetto, seconda), "")
        self.assertFalse(seconda.exists())
        self.assertIn("non riuscito", workspace.remove_worktree(self.progetto, seconda))


if __name__ == "__main__":
    unittest.main()
