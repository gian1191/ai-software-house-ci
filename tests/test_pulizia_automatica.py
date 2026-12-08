import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

import tools.pulizia_automatica as pa


def _git(cwd, *args, env=None):
    e = os.environ.copy()
    if env:
        e.update(env)
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env=e)


class TestDecidi(unittest.TestCase):
    def test_protetti(self):
        for r in ("main", "master", "HEAD"):
            self.assertIsNone(pa.decidi(r, True, 5, False, False))
            self.assertIsNone(pa.decidi(r, True, 5, False, True))

    def test_lavoro_non_in_main(self):
        self.assertIsNone(pa.decidi("feat/x", False, 5, False, False))

    def test_sessione_viva(self):
        self.assertIsNone(pa.decidi("feat/x", True, 5, True, False))

    def test_commit_recente(self):
        self.assertIsNone(pa.decidi("feat/x", True, 1, False, False))
        self.assertIsNone(pa.decidi("feat/x", True, 1.9, False, False))

    def test_pr_aperta(self):
        self.assertEqual(pa.decidi("feat/x", True, 5, False, True),
                         ("chiudi_pr", "il lavoro è già in main"))

    def test_cancella(self):
        self.assertEqual(pa.decidi("feat/x", True, 5, False, False),
                         ("cancella", "il lavoro è già in main"))


class TestPianoEsegui(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.origin = Path(self.tmp) / "origin.git"
        self.clone = Path(self.tmp) / "clone"
        subprocess.run(["git", "init", "--bare", str(self.origin)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(self.origin), str(self.clone)], check=True, capture_output=True)
        _git(self.clone, "config", "user.email", "t@t.com")
        _git(self.clone, "config", "user.name", "Tester")
        # commit iniziale su main
        (self.clone / "README.md").write_text("base\n")
        _git(self.clone, "add", "README.md")
        _git(self.clone, "commit", "-m", "initial")
        _git(self.clone, "branch", "-M", "main")
        _git(self.clone, "push", "-u", "origin", "main")

    def _old_env(self):
        ts = int(time.time()) - 10 * 3600
        return {"GIT_AUTHOR_DATE": f"@{ts}", "GIT_COMMITTER_DATE": f"@{ts}"}

    def test_piano_e_esegui(self):
        # ramo unito in main con data vecchia
        _git(self.clone, "checkout", "-b", "feature/oldbranch")
        (self.clone / "old.txt").write_text("old\n")
        _git(self.clone, "add", "old.txt", env=self._old_env())
        _git(self.clone, "commit", "-m", "old work", env=self._old_env())
        _git(self.clone, "checkout", "main")
        _git(self.clone, "merge", "--ff-only", "feature/oldbranch")
        _git(self.clone, "push", "origin", "main")
        _git(self.clone, "push", "origin", "feature/oldbranch")

        # ramo con commit non unito
        _git(self.clone, "checkout", "-b", "feature/newbranch")
        (self.clone / "new.txt").write_text("new\n")
        _git(self.clone, "add", "new.txt")
        _git(self.clone, "commit", "-m", "new work")
        _git(self.clone, "push", "origin", "feature/newbranch")
        _git(self.clone, "checkout", "main")

        with mock.patch.object(pa, "_get_open_prs", return_value={}):
            lavori = pa.piano(self.clone)
        rami = [l["ramo"] for l in lavori]
        self.assertIn("feature/oldbranch", rami)
        self.assertNotIn("feature/newbranch", rami)
        old_entry = [l for l in lavori if l["ramo"] == "feature/oldbranch"][0]
        self.assertEqual(old_entry["azione"], "cancella")

        # esegui
        pa.esegui(lavori, self.clone)

        # oldbranch cancellato da origin
        ls = _git(self.clone, "ls-remote", "--heads", "origin", "feature/oldbranch")
        self.assertEqual(ls.stdout.strip(), "")
        # newbranch resta
        ls2 = _git(self.clone, "ls-remote", "--heads", "origin", "feature/newbranch")
        self.assertNotEqual(ls2.stdout.strip(), "")


class TestEtaSenzaRisposta(unittest.TestCase):
    def test_vuoto_o_comando_fallito_danno_niente(self):
        """C69: finito bene senza uscita, o finito male con un'uscita: l'età è zero tutte e due le volte."""
        for codice, uscita in ((0, ""), (1, "1000000\n")):
            esito = subprocess.CompletedProcess([], codice, stdout=uscita, stderr="")
            with mock.patch.object(pa, "_run", return_value=esito):
                self.assertEqual(pa._get_last_commit_age_hours(Path("."), "origin/ai/x"), 0.0, (codice, uscita))


if __name__ == "__main__":
    unittest.main()
