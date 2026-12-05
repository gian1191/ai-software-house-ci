import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_allinea


def git(cartella, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cartella,
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


class PromozioneAllineaTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        radice = Path(self.d.name)
        self.remoto = radice / "remoto.git"
        self.lavoro = radice / "lavoro"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remoto)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.lavoro)], check=True, capture_output=True)
        git(self.lavoro, "config", "user.name", "t")  # su GitHub non c'è un autore: commit-tree lo vuole
        git(self.lavoro, "config", "user.email", "t@t")
        git(self.lavoro, "checkout", "-q", "-b", "main")
        (self.lavoro / "a.txt").write_text("uno\n")
        git(self.lavoro, "add", "."); git(self.lavoro, "commit", "-qm", "inizio")
        git(self.lavoro, "push", "-q", "origin", "main")
        git(self.lavoro, "checkout", "-q", "-b", "sviluppo")
        (self.lavoro / "a.txt").write_text("due\n")
        (self.lavoro / "doc.txt").write_text("solo sviluppo\n")
        git(self.lavoro, "add", "."); git(self.lavoro, "commit", "-qm", "lavoro")
        git(self.lavoro, "push", "-q", "origin", "sviluppo")

    def promuovi(self, titolo="Promozione da sviluppo abc1234: x"):
        git(self.lavoro, "checkout", "-q", "main")
        (self.lavoro / "a.txt").write_text("due\n")
        git(self.lavoro, "commit", "-qam", titolo)
        git(self.lavoro, "push", "-q", "origin", "main")
        git(self.lavoro, "checkout", "-q", "sviluppo")

    def test_porta_main_in_sviluppo_senza_cambiare_i_file(self):
        self.promuovi()
        esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("main portato in sviluppo", esito)
        git(self.lavoro, "fetch", "-q", "origin")
        git(self.lavoro, "merge-base", "--is-ancestor", "origin/main", "origin/sviluppo")
        self.assertEqual(git(self.lavoro, "rev-parse", "origin/sviluppo^{tree}"), git(self.lavoro, "rev-parse", "sviluppo^{tree}"))
        self.assertEqual(git(self.lavoro, "show", "origin/sviluppo:doc.txt"), "solo sviluppo")

    def test_porta_main_in_sviluppo_con_commit_di_unione(self):
        self.promuovi()
        esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("main portato in sviluppo", esito)
        git(self.lavoro, "fetch", "-q", "origin")
        git(self.lavoro, "merge-base", "--is-ancestor", "origin/main", "origin/sviluppo")
        self.assertEqual(git(self.lavoro, "rev-parse", "origin/sviluppo^{tree}"), git(self.lavoro, "rev-parse", "sviluppo^{tree}"))
        self.assertEqual(git(self.lavoro, "show", "origin/sviluppo:doc.txt"), "solo sviluppo")

    def test_porta_main_in_sviluppo_con_sviluppo_gia_allineato(self):
        self.promuovi()
        promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("contiene già main", promozione_allinea.porta_main_in_sviluppo(self.lavoro))

    def test_se_gia_allineato_non_fa_niente(self):
        self.promuovi()
        promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("contiene già main", promozione_allinea.porta_main_in_sviluppo(self.lavoro))

    def test_con_lavoro_vero_in_main_non_tocca_sviluppo(self):
        self.promuovi("fix diretto in main")
        prima = git(self.lavoro, "rev-parse", "origin/sviluppo")
        self.assertIn("non sono promozioni", promozione_allinea.porta_main_in_sviluppo(self.lavoro))
        git(self.lavoro, "fetch", "-q", "origin")
        self.assertEqual(prima, git(self.lavoro, "rev-parse", "origin/sviluppo"))

    def test_errore_di_git_non_solleva(self):
        def rotto(*a, **k):
            raise OSError("git non trovato")
        self.assertIn("non fatto", promozione_allinea.porta_main_in_sviluppo(self.lavoro, esegui=rotto))

    def test_errore_generico_non_solleva(self):
        def rotto(*a, **k):
            raise ValueError("argomento non valido")
        self.assertIn("non fatto", promozione_allinea.porta_main_in_sviluppo(self.lavoro, esegui=rotto))

    def rifiuta(self, comando):
        def esegui(args, **k):
            if comando in args:
                return subprocess.CompletedProcess(args, 1, "", "")
            return subprocess.run(args, **k)
        return esegui

    def test_fetch_non_riuscito(self):
        self.assertIn("fetch non riuscito", promozione_allinea.porta_main_in_sviluppo(self.lavoro, self.rifiuta("fetch")))

    def test_commit_di_unione_non_creato(self):
        self.promuovi()
        esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro, self.rifiuta("commit-tree"))
        self.assertIn("commit di unione non creato", esito)

    def test_push_sempre_rifiutato(self):
        self.promuovi()
        self.assertIn("riprovo al prossimo giro", promozione_allinea.porta_main_in_sviluppo(self.lavoro, self.rifiuta("push")))

    def test_senza_identita_git_crea_comunque_il_commit(self):
        """Come su un runner pulito: nessun autore nel repository, globale o nell'ambiente (ripresa dalla PR 729)."""
        self.promuovi()
        git(self.lavoro, "config", "--unset", "user.name")
        git(self.lavoro, "config", "--unset", "user.email")
        git(self.lavoro, "config", "user.useConfigOnly", "true")  # git non deve indovinare l'autore dalla macchina
        senza = {k: v for k, v in os.environ.items()
                 if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")) and k != "EMAIL"}
        senza.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        with mock.patch.dict(os.environ, senza, clear=True):
            self.assertIn("main portato in sviluppo", promozione_allinea.porta_main_in_sviluppo(self.lavoro))


if __name__ == "__main__":
    unittest.main()
