"""Avviso sui file toccati da più lavori: temi git veri, GitHub finto."""
import io
import json
import runpy
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import sovrapposizioni as s


def git(cartella, *args):
    subprocess.run(["git", *args], cwd=cartella, capture_output=True, check=True)


def con_gh(testo, rc=0):
    def esegui(comando, **kw):
        if comando[0] == "gh":
            return subprocess.CompletedProcess(comando, rc, stdout=testo, stderr="")
        return subprocess.run(comando, **kw)
    return esegui


PR = json.dumps([{"number": 7, "headRefName": "ai-house/X", "files": [{"path": "comune.py"}]},
                 {"number": 8, "headRefName": "ai/uno", "files": [{"path": "comune.py"}]},
                 {"number": 9, "headRefName": "sviluppo", "files": [{"path": "comune.py"}]}])


class SovrapposizioniTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.radice = Path(d.name) / "radice"
        self.radice.mkdir()
        git(self.radice, "init", "--quiet", "-b", "sviluppo")
        git(self.radice, "config", "user.email", "p@p")
        git(self.radice, "config", "user.name", "p")
        (self.radice / "comune.py").write_text("a\n")
        git(self.radice, "add", "-A")
        git(self.radice, "commit", "--quiet", "-m", "x")
        git(self.radice, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        for tema in ("uno", "due", "vuoto"):
            git(self.radice, "worktree", "add", "--quiet", "-b", f"ai/{tema}", f"work/{tema}")
        uno = self.radice / "work" / "uno"
        (uno / "comune.py").write_text("b\n")
        git(uno, "commit", "--quiet", "-am", "y")
        (self.radice / "work" / "due" / "comune.py").write_text("c\n")
        (self.radice / "work" / "due" / "solo.py").write_text("c\n")
        (self.radice / "work" / "non-git").mkdir()

    def test_temi_con_commit_e_modifiche_non_salvate(self):
        trovati = s.temi(self.radice, "sviluppo")
        self.assertEqual(trovati, {"tema due": ("ai/due", {"comune.py", "solo.py"}),
                                   "tema uno": ("ai/uno", {"comune.py"})})
        self.assertEqual(s.temi(self.radice, "sviluppo", adesso=time.time() + 10 * 86400), {})

    def test_avvisi_di_un_tema_senza_la_sua_pr(self):
        lavori = {**s.temi(self.radice, "sviluppo"), **s.richieste(self.radice, con_gh(PR))}
        self.assertEqual(s.avvisi(lavori, "uno"), ["attenzione: comune.py lo tocca anche tema due, PR 7"])
        self.assertEqual(s.avvisi(lavori), ["attenzione: comune.py (tema due) lo tocca anche tema uno, PR 7, PR 8"])
        self.assertEqual(s.avvisi(lavori, "sconosciuto"), [])

    def test_github_muto_o_strano(self):
        self.assertIsNone(s.richieste(self.radice, con_gh("", 1)))
        self.assertIsNone(s.richieste(self.radice, con_gh('[{"number": 1}]')))

        def rotto(comando, **kw):
            raise OSError("niente")
        self.assertIsNone(s.richieste(self.radice, rotto))

    def test_comando_avvisa_e_non_blocca(self):
        uscita = io.StringIO()
        with redirect_stdout(uscita), mock.patch.object(s, "MASSIMO", 0):
            self.assertEqual(s.main(["--radice", str(self.radice)], con_gh("", 1)), 0)
        self.assertIn("GitHub non risponde", uscita.getvalue())
        self.assertIn("altri 1 file", uscita.getvalue())
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            s.main(["--radice", str(self.radice), "--tema", "uno"], con_gh(PR))
        self.assertIn("comune.py lo tocca anche", uscita.getvalue())

    def test_avvio_da_riga_di_comando(self):
        with mock.patch("sys.argv", ["s", "--help"]), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            runpy.run_path(s.__file__, run_name="__main__")


if __name__ == "__main__":
    unittest.main()
