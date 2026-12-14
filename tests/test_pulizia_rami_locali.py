import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_locali


def g(cartella, *a):
    subprocess.run(["git", *a], cwd=cartella, check=True, capture_output=True)


def rami(cartella):
    return subprocess.run(["git", "branch"], cwd=cartella, capture_output=True, text=True).stdout


class RamiLocaliTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        base = Path(self.t.name)
        origine = base / "o.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origine)], check=True)
        self.c = base / "c"
        subprocess.run(["git", "clone", "-q", str(origine), str(self.c)], check=True, capture_output=True)
        g(self.c, "config", "user.email", "a@b.c")
        g(self.c, "config", "user.name", "t")
        (self.c / "a").write_text("1")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "uno")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        g(self.c, "fetch", "-q", "origin")
        patcher = mock.patch.object(pulizia_rami_locali, "_sessione_viva", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        # qui ogni ramo conta già vecchio (C93): l'età dei rami appena nati la prova test_pulizia_rami_locali_giovani
        eta = mock.patch.object(pulizia_rami_locali, "ORE_GIOVANE", 0)
        eta.start()
        self.addCleanup(eta.stop)

    def tearDown(self):
        self.t.cleanup()

    def test_toglie_ramo_in_main_e_lascia_quello_con_lavoro(self):
        g(self.c, "branch", "ai/vecchio")
        g(self.c, "checkout", "-q", "-b", "ai/nuovo")
        (self.c / "b").write_text("2")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "due")
        g(self.c, "checkout", "-q", "main")
        righe = pulizia_rami_locali.passo(self.c)
        self.assertNotIn("ai/vecchio", rami(self.c))
        self.assertIn("ai/nuovo", rami(self.c))
        self.assertTrue(any("ai/vecchio" in r for r in righe))

    def test_non_tocca_rami_con_altro_prefisso(self):
        g(self.c, "branch", "altro/x")
        pulizia_rami_locali.passo(self.c)
        self.assertIn("altro/x", rami(self.c))

    def test_toglie_la_cartella_pulita_del_ramo(self):
        cartella = Path(self.t.name) / "wt"
        g(self.c, "worktree", "add", "-q", "-b", "ai-house/x", str(cartella))
        pulizia_rami_locali.passo(self.c)
        self.assertFalse(cartella.exists())
        self.assertNotIn("ai-house/x", rami(self.c))

    def test_lascia_la_cartella_non_pulita(self):
        cartella = Path(self.t.name) / "wt"
        g(self.c, "worktree", "add", "-q", "-b", "ai/sporco", str(cartella))
        (cartella / "nuovo").write_text("x")
        pulizia_rami_locali.passo(self.c)
        self.assertTrue(cartella.exists())
        self.assertIn("ai/sporco", rami(self.c))

    def _ramo_squash(self):
        g(self.c, "checkout", "-q", "-b", "ai/squash")
        (self.c / "s").write_text("3")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "tre")
        g(self.c, "checkout", "-q", "main")
        g(self.c, "merge", "-q", "--squash", "ai/squash")
        g(self.c, "commit", "-qm", "squash")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        g(self.c, "fetch", "-q", "origin")

    def test_toglie_ramo_unito_con_squash(self):
        self._ramo_squash()
        pulizia_rami_locali.passo(self.c)
        self.assertNotIn("ai/squash", rami(self.c))

    def test_prova_non_cancella_niente(self):
        self._ramo_squash()
        righe = pulizia_rami_locali.passo(self.c, applica=False)
        self.assertIn("ai/squash", rami(self.c))
        self.assertTrue(any("Toglierei" in r and "ai/squash" in r for r in righe))

    def _ramo_con_lavoro_gone(self, nome):
        g(self.c, "checkout", "-qb", nome)
        (self.c / "b").write_text("2")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "lavoro")
        g(self.c, "push", "-q", "-u", "origin", nome)
        g(self.c, "checkout", "-q", "main")
        g(self.c, "push", "-q", "origin", "--delete", nome)
        g(self.c, "fetch", "-q", "--prune", "origin")

    def _gh(self, punta):
        def esegui(cmd, **kw):
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, 0, stdout=f'[{{"headRefOid": "{punta}"}}]', stderr="")
            return subprocess.run(cmd, **kw)
        return esegui

    def test_toglie_ramo_con_remoto_sparito_e_pr_unita(self):
        self._ramo_con_lavoro_gone("claude/tema")
        punta = subprocess.run(["git", "rev-parse", "claude/tema"], cwd=self.c, capture_output=True, text=True).stdout.strip()
        pulizia_rami_locali.passo(self.c, esegui=self._gh(punta))
        self.assertNotIn("claude/tema", rami(self.c))

    def test_lascia_ramo_se_la_pr_unita_ha_un_altro_ultimo_commit(self):
        self._ramo_con_lavoro_gone("claude/tema")
        pulizia_rami_locali.passo(self.c, esegui=self._gh("0" * 40))
        self.assertIn("claude/tema", rami(self.c))

    def test_cartella_con_solo_venv_conta_pulita(self):
        self._ramo_squash()
        wt = Path(self.t.name) / "wt"
        g(self.c, "worktree", "add", "-q", str(wt), "ai/squash")
        (wt / ".venv").symlink_to(self.c)
        pulizia_rami_locali.passo(self.c)
        self.assertNotIn("ai/squash", rami(self.c))
        self.assertFalse(wt.exists())


if __name__ == "__main__":
    unittest.main()
