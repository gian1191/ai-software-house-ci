"""Test di regressione per promozione_allinea: verifica che commit-tree funzioni senza config Git locale.

Questo test riproduce l'ambiente CI dove user.name/user.email non sono configurati,
assicurando che le variabili d'ambiente GIT_AUTHOR_* e GIT_COMMITTER_* permettano
la creazione del commit di unione.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import promozione_allinea


def git(cartella, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cartella,
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


class PromozioneAllineaRegressionTest(unittest.TestCase):
    """Test che simulano l'ambiente CI senza config Git locale."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        radice = Path(self.d.name)
        self.remoto = radice / "remoto.git"
        self.lavoro = radice / "lavoro"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remoto)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.lavoro)], check=True, capture_output=True)
        # NOTA: NON configuriamo user.name/user.email qui, simulando l'ambiente CI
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

    def test_commit_tree_funziona_senza_config_git_locale(self):
        """Il commit di unione deve essere creato anche senza user.name/user.email nel repo locale."""
        self.promuovi()
        # Usa subprocess.run reale (non il wrapper git() che imposta -c user.name)
        # per verificare che le env vars GIT_AUTHOR_* funzionino
        esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("main portato in sviluppo", esito)
        # Verifica che l'albero di sviluppo non sia cambiato
        subprocess.run(["git", "-C", str(self.lavoro), "fetch", "-q", "origin"], check=True)
        subprocess.run(["git", "-C", str(self.lavoro), "merge-base", "--is-ancestor", "origin/main", "origin/sviluppo"], check=True)
        albero_sviluppo = subprocess.run(["git", "-C", str(self.lavoro), "rev-parse", "origin/sviluppo^{tree}"], capture_output=True, text=True, check=True).stdout.strip()
        albero_locale = subprocess.run(["git", "-C", str(self.lavoro), "rev-parse", "sviluppo^{tree}"], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(albero_sviluppo, albero_locale)
        self.assertEqual(subprocess.run(["git", "-C", str(self.lavoro), "show", "origin/sviluppo:doc.txt"], capture_output=True, text=True, check=True).stdout.strip(), "solo sviluppo")

    def test_già_allineato_senza_config_git_locale(self):
        """Se sviluppo contiene già main, deve restituire il messaggio corretto senza config Git locale."""
        self.promuovi()
        promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
        self.assertIn("contiene già main", esito)


if __name__ == "__main__":
    unittest.main()
