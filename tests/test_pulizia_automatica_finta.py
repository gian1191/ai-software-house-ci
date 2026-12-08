"""Prove di pulizia_automatica con comandi finti: nessun git o gh vero."""
import io
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import mock

from tools import pulizia_automatica as pa


def esito(codice=0, out="", err=""):
    return subprocess.CompletedProcess([], codice, out, err)


class GitFinto:
    """Risponde ai comandi per prefisso; ricorda quelli ricevuti."""

    def __init__(self, risposte):
        self.risposte = risposte
        self.visti = []

    def __call__(self, cmd, cwd, check=False):
        self.visti.append(cmd)
        for prefisso, risposta in self.risposte.items():
            if " ".join(cmd).startswith(prefisso):
                return risposta
        return esito()


class FunzioniGitTest(unittest.TestCase):
    cwd = Path("/finto")

    def run_con(self, risposte):
        return mock.patch.object(pa, "_run", GitFinto(risposte))

    def test_run_senza_programma(self):
        with mock.patch.object(pa.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(pa._run(["gh"], self.cwd).returncode, 127)
        self.assertIn("/bin", pa._env()["PATH"])

    def test_rami_remoti(self):
        with self.run_con({"git branch -r": esito(out="origin/a\n\norigin/b\n")}):
            self.assertEqual(pa._get_remote_branches(self.cwd), ["origin/a", "origin/b"])
        with self.run_con({"git branch -r": esito(1)}):
            self.assertEqual(pa._get_remote_branches(self.cwd), [])

    def test_coperto_da_main(self):
        with mock.patch.object(pa, "riferimento", return_value="origin/main"):
            with self.run_con({"git merge-tree": esito(out="ALBERO\n"), "git rev-parse": esito(out="ALBERO\n")}):
                self.assertTrue(pa._coperto_da_main(self.cwd, "x"))
            with self.run_con({"git merge-tree": esito(out="ALTRO\n"), "git rev-parse": esito(out="ALBERO\n")}):
                self.assertFalse(pa._coperto_da_main(self.cwd, "x"))
            with self.run_con({"git merge-tree": esito(1)}):
                self.assertFalse(pa._coperto_da_main(self.cwd, "x"))

    def test_lavoro_nuovo(self):
        with mock.patch.object(pa, "riferimento", return_value="origin/main"):
            with self.run_con({"git cherry": esito(1)}):
                self.assertTrue(pa._has_new_work(self.cwd, "origin/x"))
            with self.run_con({"git cherry": esito(out="- abc\n")}):
                self.assertFalse(pa._has_new_work(self.cwd, "origin/x"))
            with self.run_con({"git cherry": esito(out="+ abc\n"), "git merge-tree": esito(1)}):
                self.assertTrue(pa._has_new_work(self.cwd, "origin/x"))

    def test_eta_ultimo_commit(self):
        with self.run_con({"git log": esito(out=str(int(time.time()) - 7200))}):
            self.assertAlmostEqual(pa._get_last_commit_age_hours(self.cwd, "origin/x"), 2, delta=0.1)
        with self.run_con({"git log": esito(out="non un numero")}):
            self.assertEqual(pa._get_last_commit_age_hours(self.cwd, "origin/x"), 0.0)
        with self.run_con({"git log": esito(1)}):
            self.assertEqual(pa._get_last_commit_age_hours(self.cwd, "origin/x"), 0.0)

    def test_sessione_viva(self):
        self.assertFalse(pa._is_session_alive(self.cwd, "origin/"))
        with self.run_con({"ps": esito(out="python sessione-x")}):
            self.assertTrue(pa._is_session_alive(self.cwd, "origin/ai/sessione-x"))
        with self.run_con({"ps": esito(1)}), mock.patch("tools.sessione_attiva.eventi_recenti", return_value=True):
            self.assertTrue(pa._is_session_alive(self.cwd, "origin/ai/sessione-x"))
        with self.run_con({"ps": esito(out="niente")}), \
                mock.patch("tools.sessione_attiva.eventi_recenti", return_value=False):
            self.assertFalse(pa._is_session_alive(self.cwd, "origin/ai/sessione-x"))
        with mock.patch.object(pa, "_run", side_effect=RuntimeError):
            self.assertFalse(pa._is_session_alive(self.cwd, "origin/ai/sessione-x"))

    def test_pr_aperte(self):
        with self.run_con({"gh pr list": esito(out='[{"number": 4, "headRefName": "a"}]')}):
            self.assertEqual(pa._get_open_prs(self.cwd), {"a": 4})
        with self.run_con({"gh pr list": esito(1, err="no")}), mock.patch.object(pa, "registra") as registra:
            self.assertIsNone(pa._get_open_prs(self.cwd))
        self.assertIn("Non riesco a leggere", registra.call_args[0][1][0])
        with self.run_con({"gh pr list": esito(out="non json")}), mock.patch.object(pa, "registra") as registra:
            self.assertIsNone(pa._get_open_prs(self.cwd))
        self.assertIn("illeggibile", registra.call_args[0][1][0])

    def test_worktree_locali(self):
        testo = "worktree /a\nHEAD 111\nbranch refs/heads/x\n\nworktree /b\nHEAD 222\n"
        with self.run_con({"git worktree list": esito(out=testo)}):
            self.assertEqual(pa._get_local_worktrees(self.cwd),
                             [{"path": "/a", "head": "111", "branch": "refs/heads/x"}, {"path": "/b", "head": "222"}])
        with self.run_con({"git worktree list": esito(1)}):
            self.assertEqual(pa._get_local_worktrees(self.cwd), [])


class EseguiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.wt = self.cwd / "wt"
        self.wt.mkdir()
        self.lavoro = {"ramo": "ai/x", "azione": "togli", "motivo": "già in main", "pr": 7}
        patcher = mock.patch.object(pa, "registra")
        self.registra = patcher.start()
        self.addCleanup(patcher.stop)

    def corri(self, risposte, lavoro=None):
        finto = GitFinto({"git rev-list --count": esito(out="0\n"), **risposte})  # niente commit solo locali
        trovati = [{"path": str(self.wt), "branch": "refs/heads/ai/x"}]
        with mock.patch.object(pa, "_run", finto), mock.patch.object(pa, "_get_local_worktrees", return_value=trovati):
            righe = pa.esegui([lavoro or self.lavoro], self.cwd, lambda _m: None)
        return righe, finto

    def test_tutto_va_bene(self):
        righe, finto = self.corri({})
        testo = "\n".join(righe)
        for atteso in ("Tolgo la PR #7", "PR #7 chiusa", "Ramo remoto ai/x cancellato", "Rimosso worktree", "Cancellato ramo locale"):
            self.assertIn(atteso, testo)
        self.registra.assert_called_once()

    def test_senza_pr(self):
        righe, finto = self.corri({}, {**self.lavoro, "pr": None})
        self.assertTrue(righe[0].startswith("Tolgo il ramo ai/x"))
        self.assertFalse(any(c[:3] == ["gh", "pr", "close"] for c in finto.visti))

    def test_chiusura_pr_fallita_ferma_tutto(self):
        righe, finto = self.corri({"gh pr close": esito(1, err="no")})
        self.assertIn("Fallita chiusura PR #7", "\n".join(righe))
        self.assertFalse(any(c[:2] == ["git", "push"] for c in finto.visti))

    def test_ramo_remoto_non_cancellato(self):
        righe, finto = self.corri({"git push": esito(1, err="no")})
        self.assertIn("Fallita cancellazione ramo remoto", "\n".join(righe))
        self.assertFalse(any(c[:3] == ["git", "worktree", "remove"] for c in finto.visti))

    def test_worktree_sporca_resta(self):
        righe, finto = self.corri({"git status": esito(out=" M file")})
        self.assertNotIn("Rimosso worktree", "\n".join(righe))

    def test_worktree_non_rimossa(self):
        righe, _ = self.corri({"git worktree remove": esito(1, err="occupata")})
        self.assertIn("Fallita rimozione worktree", "\n".join(righe))

    def test_ramo_locale_non_cancellato(self):
        righe, _ = self.corri({"git branch -d": esito(1, err="no")})
        self.assertIn("Fallita cancellazione ramo locale", "\n".join(righe))

    def test_commit_solo_locali_cartella_resta(self):
        righe, finto = self.corri({"git rev-list --count": esito(out="1\n")})
        self.assertIn("ha commit non spinti", "\n".join(righe))
        self.assertFalse(any(c[:3] == ["git", "worktree", "remove"] for c in finto.visti))


class MainTest(unittest.TestCase):
    def corri(self, argv, lavori, prepara=None):
        buf, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".git").mkdir()
            nomi = ("promozione_giro", "pulizia_superate", "pulizia_rami_locali", "pulizia_rami_inutili", "pulizia_runs",
                    "pulizia_fila", "pulizia_non_pronti", "pulizia_sessioni_inutili", "pulizia_sessioni_superate",
                    "pulizia_cestino")
            import importlib
            moduli = {n: importlib.import_module(f"tools.{n}") for n in nomi}
            patch = [mock.patch.object(m, "passo", return_value=[f"riga-{n}"]) for n, m in moduli.items() if n != "pulizia_runs"]
            patch += [mock.patch.object(moduli["pulizia_runs"], "piano_runs", return_value=["cartella"]),
                      mock.patch.object(moduli["pulizia_runs"], "esegui_runs"),
                      mock.patch.object(pa, "piano", return_value=lavori),
                      mock.patch.object(pa, "esegui"), mock.patch.object(pa, "registra"),
                      mock.patch.object(pa.sys, "argv", ["x", "--cwd", d, *argv])]
            with contextlib_stack(patch), redirect_stdout(buf), redirect_stderr(err):
                try:
                    pa.main()
                except SystemExit as uscita:
                    return uscita.code, buf.getvalue(), err.getvalue()
        return None, buf.getvalue(), err.getvalue()

    def test_non_e_un_repository(self):
        buf, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pa.sys, "argv", ["x", "--cwd", d]), \
                redirect_stderr(err), self.assertRaises(SystemExit) as uscita:
            pa.main()
        self.assertEqual(uscita.exception.code, 1)

    def test_senza_esegui_mostra_soltanto(self):
        lavori = [{"ramo": "a", "azione": "x", "motivo": "m", "pr": 3}, {"ramo": "b", "azione": "x", "motivo": "m"}]
        _, out, _ = self.corri([], lavori)
        self.assertIn("Toglierei la cartella runs/cartella", out)
        self.assertIn("Toglierei la PR #3 e il ramo a: m.", out)
        self.assertIn("Toglierei il ramo b: m.", out)

    def test_senza_lavori(self):
        _, out, _ = self.corri([], [])
        self.assertIn("Niente da togliere.", out)

    def test_con_esegui_lancia_tutte_le_pulizie(self):
        lavori = [{"ramo": "a", "azione": "x", "motivo": "m"}]
        _, out, _ = self.corri(["--esegui"], lavori)
        for nome in ("promozione_giro", "pulizia_superate", "pulizia_rami_locali", "pulizia_cestino"):
            self.assertIn(f"riga-{nome}", out)


def contextlib_stack(patch):
    import contextlib
    pila = contextlib.ExitStack()
    for p in patch:
        pila.enter_context(p)
    return pila


if __name__ == "__main__":
    unittest.main()
