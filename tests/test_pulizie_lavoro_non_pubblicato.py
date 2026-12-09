"""Le pulizie (clean_sessions e la pulizia automatica) non cancellano mai lavoro che non è su GitHub.

Prove con git vero in una cartella temporanea: un «origin» nudo e un clone, come sul Mac.
"""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
import tools.pulizia_automatica as pa


def _git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


def _esiste(cwd, ref):
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref], cwd=str(cwd),
                          capture_output=True, text=True).returncode == 0


def _commit(cwd, nome):
    (Path(cwd) / nome).write_text(nome + "\n")
    _git(cwd, "add", nome)
    _git(cwd, "commit", "-q", "-m", nome)
    return _git(cwd, "rev-parse", "HEAD")


class _ConRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patch = mock.patch.dict(os.environ, {"RAMO_BASE": "main", "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t",
                                             "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t"})
        patch.start()
        self.addCleanup(patch.stop)
        self.origin = self.tmp / "origin.git"
        self.clone = self.tmp / "progetto"
        _git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        _git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))
        _git(self.clone, "checkout", "-q", "-B", "main")
        _commit(self.clone, "base.txt")
        _git(self.clone, "push", "-q", "-u", "origin", "main")


class TestCleanSessions(_ConRepo):
    """orchestrator.clean_sessions (--clean): il ramo si toglie solo se il lavoro è già al sicuro."""

    def _sessione(self, nome):
        casa = self.tmp / "casa"
        run_dir = casa / "runs" / nome
        run_dir.mkdir(parents=True)
        wt = run_dir / "worktree"
        _git(self.clone, "worktree", "add", "-q", "-b", f"ai-house/{nome}", str(wt), "main")
        sha = _commit(wt, f"{nome}.txt")
        (run_dir / "finished").write_text("fatto\n")
        return casa, wt, sha

    def _pulisci(self, casa):
        uscita = io.StringIO()
        with mock.patch.object(orch, "HOUSE_DIR", casa), contextlib.redirect_stdout(uscita):
            tolte = orch.clean_sessions()
        return tolte, uscita.getvalue()

    def test_lavoro_mai_spinto_ramo_tenuto(self):
        casa, wt, sha = self._sessione("s1")
        tolte, uscita = self._pulisci(casa)
        self.assertEqual(tolte, ["s1"])
        self.assertFalse(wt.exists())  # la cartella di lavoro si toglie
        self.assertTrue(_esiste(self.clone, "refs/heads/ai-house/s1"))  # il ramo resta
        self.assertEqual(_git(self.clone, "rev-parse", "refs/heads/ai-house/s1"), sha)
        self.assertIn("ramo tenuto: il lavoro non è pubblicato", uscita)

    def test_unito_nella_base_ramo_tolto(self):
        casa, _wt, _sha = self._sessione("s2")
        _git(self.clone, "merge", "-q", "--no-ff", "-m", "unisce s2", "ai-house/s2")
        _git(self.clone, "push", "-q", "origin", "main")
        _tolte, uscita = self._pulisci(casa)
        self.assertFalse(_esiste(self.clone, "refs/heads/ai-house/s2"))
        self.assertNotIn("ramo tenuto", uscita)

    def test_gia_su_github_ramo_tolto(self):
        casa, _wt, _sha = self._sessione("s3")
        _git(self.clone, "push", "-q", "origin", "ai-house/s3")
        self._pulisci(casa)
        self.assertFalse(_esiste(self.clone, "refs/heads/ai-house/s3"))
        self.assertTrue(_esiste(self.origin, "refs/heads/ai-house/s3"))

    def test_unito_solo_in_locale_ramo_tolto(self):
        casa, _wt, _sha = self._sessione("s4")
        _git(self.clone, "merge", "-q", "--no-ff", "-m", "unisce s4", "ai-house/s4")  # unito in HEAD, non spinto
        _tolte, uscita = self._pulisci(casa)
        self.assertFalse(_esiste(self.clone, "refs/heads/ai-house/s4"))
        self.assertNotIn("ramo tenuto", uscita)


class TestCartellaConFileNonSalvati(_ConRepo):
    """B80: la pulizia a mano non toglie la cartella di una sessione finita che ha file non salvati."""

    _sessione = TestCleanSessions._sessione
    _pulisci = TestCleanSessions._pulisci

    def test_file_nuovo_mai_aggiunto_cartella_e_ramo_restano(self):
        casa, wt, sha = self._sessione("s5")
        (wt / "appunti.txt").write_text("scritto ma non salvato\n")
        tolte, uscita = self._pulisci(casa)
        self.assertEqual(tolte, [])
        self.assertEqual((wt / "appunti.txt").read_text(), "scritto ma non salvato\n")
        self.assertEqual(_git(self.clone, "rev-parse", "refs/heads/ai-house/s5"), sha)
        self.assertIn("📌 s5: cartella tenuta: ha 1 file non salvato", uscita)
        self.assertIn("appunti.txt", uscita)

    def test_file_cambiato_restano_e_solo_tre_nomi(self):
        casa, wt, _sha = self._sessione("s6")
        (wt / "s6.txt").write_text("cambiato\n")
        for nome in ("b.txt", "c.txt", "d.txt"):
            (wt / nome).write_text(nome)
        tolte, uscita = self._pulisci(casa)
        self.assertEqual(tolte, [])
        self.assertEqual((wt / "s6.txt").read_text(), "cambiato\n")
        self.assertTrue(_esiste(self.clone, "refs/heads/ai-house/s6"))
        self.assertIn("ha 4 file non salvati", uscita)
        self.assertIn("…", uscita)

    def test_stato_illeggibile_cartella_resta(self):
        casa, wt, _sha = self._sessione("s7")
        (wt / ".git").write_text("gitdir: /non/esiste\n")  # git status nella cartella fallisce
        tolte, uscita = self._pulisci(casa)
        self.assertEqual(tolte, [])
        self.assertTrue((wt / "s7.txt").exists())
        self.assertTrue(_esiste(self.clone, "refs/heads/ai-house/s7"))
        self.assertIn("cartella tenuta: non riesco a leggere", uscita)

    def test_dry_run_non_tocca_niente(self):
        casa, wt, _sha = self._sessione("s8")
        _casa, pulita, _ = self._sessione("s9")
        (wt / "appunti.txt").write_text("x")
        uscita = io.StringIO()
        with mock.patch.object(orch, "HOUSE_DIR", casa), contextlib.redirect_stdout(uscita):
            tolte = orch.clean_sessions(dry_run=True)
        self.assertEqual(tolte, ["s9"])
        self.assertTrue((wt / "appunti.txt").exists())
        self.assertTrue(pulita.exists())
        self.assertTrue(_esiste(self.clone, "refs/heads/ai-house/s9"))
        self.assertIn("📌 s8: cartella tenuta: ha 1 file non salvato", uscita.getvalue())

    def test_git_rifiuta_la_rimozione_cartella_e_ramo_restano(self):
        casa, wt, _sha = self._sessione("s10")
        (wt / "arrivato-dopo.txt").write_text("x")  # comparso tra il controllo e la rimozione
        with mock.patch.object(orch.workspace, "file_non_salvati", return_value=[]):
            tolte, uscita = self._pulisci(casa)
        self.assertEqual(tolte, [])
        self.assertTrue((wt / "arrivato-dopo.txt").exists())
        self.assertTrue(_esiste(self.clone, "refs/heads/ai-house/s10"))
        self.assertIn("📌 s10: cartella tenuta: git worktree remove non riuscito", uscita)


class TestRicordoVecchioDiGithub(_ConRepo):
    """B81: prima di fidarsi di origin/<ramo> la pulizia a mano chiede a GitHub com'è il ramo adesso."""

    _sessione = TestCleanSessions._sessione
    _pulisci = TestCleanSessions._pulisci

    def test_ramo_cancellato_su_github_e_ricordato_dal_mac_tenuto(self):
        casa, _wt, sha = self._sessione("s11")
        _git(self.clone, "push", "-q", "origin", "ai-house/s11")
        _git(self.origin, "branch", "-D", "ai-house/s11")  # cancellato su GitHub, il clone se lo ricorda
        self.assertTrue(_esiste(self.clone, "refs/remotes/origin/ai-house/s11"))
        _tolte, uscita = self._pulisci(casa)
        self.assertEqual(_git(self.clone, "rev-parse", "refs/heads/ai-house/s11"), sha)
        self.assertIn("📌 s11: ramo tenuto: il lavoro non è pubblicato", uscita)

    def test_github_non_risponde_ramo_non_unito_tenuto(self):
        casa, _wt, sha = self._sessione("s12")
        _git(self.clone, "push", "-q", "origin", "ai-house/s12")
        _git(self.clone, "remote", "set-url", "origin", str(self.tmp / "sparito.git"))
        _tolte, uscita = self._pulisci(casa)
        self.assertEqual(_git(self.clone, "rev-parse", "refs/heads/ai-house/s12"), sha)
        self.assertIn("ramo tenuto", uscita)

    def test_github_non_risponde_ramo_unito_in_locale_tolto(self):
        casa, _wt, _sha = self._sessione("s13")
        _git(self.clone, "merge", "-q", "--no-ff", "-m", "unisce s13", "ai-house/s13")
        _git(self.clone, "remote", "set-url", "origin", str(self.tmp / "sparito.git"))
        _tolte, uscita = self._pulisci(casa)
        self.assertFalse(_esiste(self.clone, "refs/heads/ai-house/s13"))
        self.assertNotIn("ramo tenuto", uscita)

    def test_sha_su_github(self):
        sha = _git(self.clone, "rev-parse", "main")
        self.assertEqual(orch.workspace.sha_su_github(self.clone, "main"), sha)
        self.assertEqual(orch.workspace.sha_su_github(self.clone, "non-c-e"), "")
        with mock.patch.object(orch.workspace.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("git", 60)):
            self.assertIsNone(orch.workspace.sha_su_github(self.clone, "main"))


class TestRemoveWorktree(_ConRepo):
    """B80: tools.workspace.remove_worktree non usa la forza, se non la si chiede."""

    def _cartella_sporca(self):
        wt = self.tmp / "wt"
        _git(self.clone, "worktree", "add", "-q", "-b", "w", str(wt), "main")
        (wt / "nuovo.txt").write_text("x")
        return wt

    def test_senza_forza_rifiuta_e_dice_perche(self):
        wt = self._cartella_sporca()
        motivo = orch.workspace.remove_worktree(self.clone, wt)
        self.assertTrue((wt / "nuovo.txt").exists())
        self.assertIn("non riuscito", motivo)

    def test_con_forza_toglie(self):
        wt = self._cartella_sporca()
        self.assertEqual(orch.workspace.remove_worktree(self.clone, wt, forza=True), "")
        self.assertFalse(wt.exists())

    def test_file_non_salvati_cartella_che_non_esiste(self):
        self.assertIsNone(orch.workspace.file_non_salvati(self.tmp / "non-esiste"))


class TestPuliziaAutomatica(_ConRepo):
    """tools.pulizia_automatica.esegui: cartella e ramo locale restano se hanno commit non spinti."""

    def _ramo_unito_e_cartella(self):
        wt = self.tmp / "wt-feat"
        _git(self.clone, "worktree", "add", "-q", "-b", "feat/x", str(wt), "main")
        _commit(wt, "x.txt")
        _git(wt, "push", "-q", "origin", "feat/x")
        _git(self.clone, "merge", "-q", "--no-ff", "-m", "unisce feat/x", "feat/x")
        _git(self.clone, "push", "-q", "origin", "main")
        _git(self.clone, "fetch", "-q", "origin")
        return wt

    def _esegui(self):
        scritte = []
        righe = pa.esegui([{"ramo": "feat/x", "azione": "cancella", "motivo": "il lavoro è già in main", "pr": None}],
                          self.clone, scrivi=scritte.append)
        return righe

    def test_commit_in_piu_cartella_e_ramo_restano(self):
        wt = self._ramo_unito_e_cartella()
        solo_qui = _commit(wt, "solo-sul-mac.txt")
        righe = self._esegui()
        self.assertFalse(_esiste(self.origin, "refs/heads/feat/x"))  # il ramo su GitHub era unito: va via
        self.assertTrue(wt.exists())
        self.assertEqual(_git(self.clone, "rev-parse", "refs/heads/feat/x"), solo_qui)
        self.assertTrue(any("ha commit non spinti" in r and str(wt) in r for r in righe), righe)

    def test_senza_commit_in_piu_tolti_come_oggi(self):
        wt = self._ramo_unito_e_cartella()
        righe = self._esegui()
        self.assertFalse(wt.exists())
        self.assertFalse(_esiste(self.clone, "refs/heads/feat/x"))
        self.assertTrue(any("Cancellato ramo locale feat/x" in r for r in righe), righe)

    def test_unione_squash_senza_commit_in_piu_tolti(self):
        """Il commit remoto preso PRIMA di cancellare il ramo fa dire «niente in più» anche dopo uno squash."""
        wt = self.tmp / "wt-squash"
        _git(self.clone, "worktree", "add", "-q", "-b", "feat/x", str(wt), "main")
        _commit(wt, "y.txt")
        _git(wt, "push", "-q", "origin", "feat/x")
        _git(self.clone, "merge", "-q", "--squash", "feat/x")
        _git(self.clone, "commit", "-q", "-m", "squash di feat/x")
        _git(self.clone, "push", "-q", "origin", "main")
        _git(self.clone, "fetch", "-q", "origin")
        righe = self._esegui()
        self.assertFalse(wt.exists())
        self.assertFalse(any("ha commit non spinti" in r for r in righe), righe)

    def test_rev_list_che_fallisce_vuol_dire_ha_commit(self):
        self.assertTrue(pa._commit_solo_locali(self.clone, "ramo-che-non-esiste", ""))


if __name__ == "__main__":
    unittest.main()
