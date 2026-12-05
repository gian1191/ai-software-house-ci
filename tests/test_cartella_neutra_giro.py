"""Il giro di pulizia riporta la cartella condivisa sul ramo neutro anche con l'interruttore su sviluppo."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import cartella_neutra, pulizia_tutta

SCRIPT = Path(__file__).parent.parent / "tools" / "session_sync.sh"
AUTORE = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


class CartellaNeutraGiro(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        origin, self.repo = Path(d.name) / "origin.git", Path(d.name) / "repo"
        ambiente = mock.patch.dict(os.environ, {**AUTORE, "RAMO_BASE": "sviluppo"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(self.repo)], check=True, capture_output=True)
        self.git("checkout", "-q", "-b", "main")
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "session_sync.sh").write_text(SCRIPT.read_text())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.git("push", "-q", "-u", "origin", "main")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def ramo(self):
        return self.git("rev-parse", "--abbrev-ref", "HEAD")

    def test_senza_applica_solo_avvisa(self):
        self.assertEqual(len(cartella_neutra.passo(self.repo)), 2)  # gancio mancante e ramo main
        self.assertFalse((self.repo / ".git" / "hooks" / "post-checkout").exists())
        self.assertEqual(self.ramo(), "main")

    def test_rimette_il_ramo_neutro_e_poi_tace(self):
        righe = cartella_neutra.passo(self.repo, applica=True)
        self.assertIn("rimessa", righe[-1])
        self.assertEqual(self.ramo(), "cartella-condivisa")
        self.assertEqual(cartella_neutra.passo(self.repo, applica=True), [])

    def commit(self, nome):
        (self.repo / nome).write_text(nome)
        self.git("add", nome)
        self.git("commit", "-q", "-m", nome)
        return self.git("rev-parse", "HEAD")

    def test_gancio_checkout_main_torna_subito_sul_neutro(self):
        cartella_neutra.installa(self.repo)  # il ramo neutro ancora non c'è
        self.git("checkout", "-q", "main")
        self.assertEqual(self.ramo(), "cartella-condivisa")
        nuovo = self.commit("uno")  # neutro avanti, main fermo (come dopo il pull della fila)
        self.git("checkout", "-q", "main")
        self.assertEqual(self.ramo(), "cartella-condivisa")
        self.assertEqual(self.git("rev-parse", "HEAD"), nuovo)
        self.assertEqual(self.git("rev-parse", "main"), nuovo)
        self.git("switch", "-q", "-c", "appoggio")
        nuovo = self.commit("due")
        self.git("branch", "-f", "main", nuovo)  # main avanti, neutro fermo
        self.git("switch", "-q", "main")
        self.assertEqual(self.ramo(), "cartella-condivisa")
        self.assertEqual(self.git("rev-parse", "HEAD"), nuovo)

    def test_gancio_rami_divisi_non_perde_niente(self):
        cartella_neutra.installa(self.repo)
        self.git("checkout", "-q", "main")
        neutro = self.commit("solo-neutro")
        self.git("switch", "-q", "-c", "appoggio", "HEAD~1")
        principale = self.commit("solo-main")
        self.git("branch", "-f", "main", principale)
        self.git("checkout", "-q", "main")
        self.assertEqual(self.ramo(), "main")
        self.assertEqual(self.git("rev-parse", "cartella-condivisa"), neutro)

    def test_gancio_non_tocca_i_worktree_ne_gli_altri_rami(self):
        cartella_neutra.installa(self.repo)
        self.git("switch", "-q", "-c", "altro")
        self.assertEqual(self.ramo(), "altro")
        altrove = self.repo.parent / "wt"
        self.git("worktree", "add", "-q", str(altrove), "main")
        ramo = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=altrove, capture_output=True, text=True)
        self.assertEqual(ramo.stdout.strip(), "main")

    def test_installa_aggiorna_il_suo_e_rispetta_quello_di_altri(self):
        file = self.repo / ".git" / "hooks" / "post-checkout"
        file.parent.mkdir(exist_ok=True)
        file.write_text("#!/bin/sh\nexit 0\n")
        self.assertIn("di altri", cartella_neutra.installa(self.repo)[0])
        self.assertNotIn(cartella_neutra.SEGNO, file.read_text())
        file.write_text(cartella_neutra.SEGNO)
        self.assertIn("Installato", cartella_neutra.installa(self.repo)[0])
        self.assertEqual(file.read_text(), cartella_neutra.GANCIO)
        self.assertEqual(cartella_neutra.installa(self.repo), [])

    def test_con_modifiche_non_committate_resta_e_lo_dice(self):
        with (self.repo / "tools" / "session_sync.sh").open("a") as file:
            file.write("# modifica\n")
        righe = cartella_neutra.passo(self.repo, applica=True)
        self.assertIn("ancora su main", righe[-1])
        self.assertEqual(self.ramo(), "main")

    def test_comando_muto(self):
        def finto(comando, **_):
            return subprocess.CompletedProcess(comando, 1, "main\n" if "--abbrev-ref" in comando else "", "")
        self.assertIn("nessun messaggio", cartella_neutra.passo(self.repo, applica=True, esegui=finto)[0])

    def test_fase_nel_giro_di_pulizia(self):
        self.assertIn("cartella condivisa", [nome for nome, _ in pulizia_tutta.FASI])
        for applica in (False, True):
            with mock.patch.object(cartella_neutra, "passo", return_value=["r"]) as passo, \
                    mock.patch.object(pulizia_tutta.pulizia_automatica, "registra") as registra:
                self.assertEqual(pulizia_tutta._fase_cartella(self.repo, "o", applica, None), ["r"])
            passo.assert_called_once_with(self.repo, applica=applica)
            self.assertEqual(registra.called, applica)


if __name__ == "__main__":
    unittest.main()
