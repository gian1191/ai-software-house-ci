"""Test per i percorsi di errore di rev-parse in promozione_allinea."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from tools import promozione_allinea


class PromozioneAllineaRevparseTest(TestCase):
    """Test che i fallimenti di rev-parse vengano gestiti correttamente."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = Path(self.tmp.name)
        # repo bare come remote
        self.remoto = self.cartella / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remoto)], check=True, capture_output=True)
        # clone di lavoro
        self.lavoro = self.cartella / "lavoro"
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.lavoro)], check=True, capture_output=True)
        # config minima
        for repo in (self.lavoro,):
            subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
        # commit iniziale su main
        (self.lavoro / "a.txt").write_text("uno\n")
        subprocess.run(["git", "add", "a.txt"], cwd=self.lavoro, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "inizio"], cwd=self.lavoro, check=True, capture_output=True)
        subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/main"], cwd=self.lavoro, check=True, capture_output=True)
        # branch sviluppo
        subprocess.run(["git", "checkout", "-q", "-b", "sviluppo"], cwd=self.lavoro, check=True, capture_output=True)
        (self.lavoro / "doc.txt").write_text("solo sviluppo\n")
        subprocess.run(["git", "add", "doc.txt"], cwd=self.lavoro, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "lavoro"], cwd=self.lavoro, check=True, capture_output=True)
        subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/sviluppo"], cwd=self.lavoro, check=True, capture_output=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, args: list[str], cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.lavoro, capture_output=True, text=True)

    def test_revparse_sviluppo_fallisce(self):
        """Se rev-parse origin/sviluppo fallisce, torna messaggio appropriato."""
        with mock.patch("tools.promozione_allinea._git") as m_git:
            # fetch ok
            # merge-base non ancestor
            # _solo_promozioni True
            # rev-parse sviluppo fallisce
            m_git.side_effect = [
                mock.Mock(returncode=0),  # fetch
                mock.Mock(returncode=1),  # merge-base --is-ancestor (non ancestor)
                mock.Mock(returncode=0, stdout="Promozione da sviluppo abc\n"),  # _solo_promozioni log
                mock.Mock(returncode=1, stderr="fatal: bad revision"),  # rev-parse sviluppo
            ]
            esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
            self.assertIn("impossibile leggere origin/sviluppo", esito)

    def test_revparse_albero_fallisce(self):
        """Se rev-parse origin/sviluppo^{tree} fallisce, torna messaggio appropriato."""
        with mock.patch("tools.promozione_allinea._git") as m_git:
            m_git.side_effect = [
                mock.Mock(returncode=0),  # fetch
                mock.Mock(returncode=1),  # merge-base
                mock.Mock(returncode=0, stdout="Promozione da sviluppo abc\n"),  # _solo_promozioni
                mock.Mock(returncode=0, stdout="abc123\n"),  # rev-parse sviluppo ok
                mock.Mock(returncode=1, stderr="fatal: bad revision"),  # rev-parse albero
            ]
            esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
            self.assertIn("impossibile leggere l'albero di sviluppo", esito)

    def test_revparse_main_fallisce(self):
        """Se rev-parse origin/main fallisce, torna messaggio appropriato."""
        with mock.patch("tools.promozione_allinea._git") as m_git:
            m_git.side_effect = [
                mock.Mock(returncode=0),  # fetch
                mock.Mock(returncode=1),  # merge-base
                mock.Mock(returncode=0, stdout="Promozione da sviluppo abc\n"),  # _solo_promozioni
                mock.Mock(returncode=0, stdout="abc123\n"),  # rev-parse sviluppo
                mock.Mock(returncode=0, stdout="tree123\n"),  # rev-parse albero
                mock.Mock(returncode=1, stderr="fatal: bad revision"),  # rev-parse main
            ]
            esito = promozione_allinea.porta_main_in_sviluppo(self.lavoro)
            self.assertIn("impossibile leggere origin/main", esito)
