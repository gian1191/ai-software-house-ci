"""Una sessione nuova (nome assente da `ps`) è viva se ha scritto eventi da poco."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_locali, sessione_attiva


RADICE = Path(__file__).resolve().parents[1]
CHIEDI = """
import subprocess, sys
from pathlib import Path
from tools import pulizia_rami_inutili, sessione_attiva
print(sessione_attiva.eventi_recenti("viva"), sessione_attiva.eventi_recenti("ferma"))
def esegui(comando, **kw):
    if comando[0] in ("gh", "ps"):
        return subprocess.CompletedProcess(comando, 0, "[]" if comando[0] == "gh" else "", "")
    return subprocess.run(comando, **kw)
print("\\n".join(pulizia_rami_inutili.passo(Path.cwd(), esegui)))
"""


class DaUnThreadTest(unittest.TestCase):
    """B91: lanciata da work/<tema>, la pulizia vede le sessioni vive scritte nella runs/ della cartella condivisa."""

    def test_da_un_worktree_si_vede_la_sessione_viva_e_non_si_tocca(self):
        with tempfile.TemporaryDirectory() as d:
            casa, thread = Path(d).resolve() / "casa", Path(d).resolve() / "thread"
            shutil.copytree(RADICE / "tools", casa / "tools", ignore=lambda cartella, nomi: [
                n for n in nomi if not n.endswith(".py")])
            (casa / ".gitignore").write_text("runs/\n__pycache__/\n")
            vecchia = "2001-01-01T00:00:00"
            ambiente = {**os.environ, "GIT_COMMITTER_DATE": vecchia, "GIT_AUTHOR_DATE": vecchia, "RAMO_BASE": "main",
                        "PYTHONDONTWRITEBYTECODE": "1"}
            ambiente.pop("PYTHONPATH", None)

            def git(*args):
                subprocess.run(["git", *args], cwd=casa, env=ambiente, check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
                git("config", chiave, valore)
            git("add", ".")
            git("commit", "-q", "-m", "Unione PR 1 (viva)")
            git("update-ref", "refs/remotes/origin/main", "main")
            git("worktree", "add", "-q", "-b", "ai/tema", str(thread))
            for nome in ("viva", "ferma"):
                git("worktree", "add", "-q", "-b", f"ai-house/{nome}", str(casa / "runs" / nome / "worktree"))
            (casa / "runs" / "viva" / "events.jsonl").write_text("{}")
            fatto = subprocess.run([sys.executable, "-c", CHIEDI], cwd=thread, env=ambiente, capture_output=True, text=True)
            self.assertEqual(fatto.returncode, 0, fatto.stderr)
            self.assertEqual(fatto.stdout.splitlines()[0], "True False")
            self.assertIn("(sessione viva): ai-house/viva", fatto.stdout)
            self.assertTrue((casa / "runs" / "viva" / "worktree" / "tools").is_dir())

    def test_se_git_non_risponde_guarda_accanto_al_file(self):
        with mock.patch.object(sessione_attiva, "file_interruttore", return_value=None):
            self.assertEqual(sessione_attiva._runs_condivisa(), RADICE / "runs")


class SessioneAttivaTest(unittest.TestCase):
    def test_eventi_recenti_e_vecchi(self):
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            (runs / "S1").mkdir()
            ev = runs / "S1" / "events.jsonl"
            ev.write_text("{}")
            self.assertTrue(sessione_attiva.eventi_recenti("S1", runs))
            vecchio = time.time() - 3600
            os.utime(ev, (vecchio, vecchio))
            self.assertFalse(sessione_attiva.eventi_recenti("S1", runs))
            self.assertFalse(sessione_attiva.eventi_recenti("manca", runs))
            self.assertFalse(sessione_attiva.eventi_recenti("../x", runs))

    def test_rami_locali_vede_viva_senza_nome_in_ps(self):
        ps = mock.Mock(returncode=0, stdout="python start_house.py --task x")
        with mock.patch.object(sessione_attiva, "eventi_recenti", return_value=True):
            self.assertTrue(pulizia_rami_locali._sessione_viva("ai-house/S1", lambda *a, **k: ps))
        with mock.patch.object(sessione_attiva, "eventi_recenti", return_value=False):
            self.assertFalse(pulizia_rami_locali._sessione_viva("ai-house/S1", lambda *a, **k: ps))


if __name__ == "__main__":
    unittest.main()
