"""pulizia_rami_locali con un finto git, e le funzioni di rilancio sui processi e sui file degli eventi."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_locali as prl, rilancio


def esito(codice=0, out=""):
    return subprocess.CompletedProcess([], codice, out, "")


class FintoGit:
    """Risponde ai comandi git/ps/gh di passo() secondo una tabella semplice."""

    def __init__(self, rami, worktree="", sporco="", rimozione=0, cancella=0, unito=True):
        self.rami, self.worktree, self.sporco = rami, worktree, sporco
        self.rimozione, self.cancella, self.unito = rimozione, cancella, unito

    def __call__(self, args, **kw):
        comando = " ".join(args)
        if "rev-parse --verify" in comando:
            return esito()
        if "branch --format" in comando:
            return esito(out="\n".join(self.rami))
        if "--show-toplevel" in comando:
            return esito(out="/corrente")
        if "worktree list" in comando:
            return esito(out=self.worktree)
        if args[0] == "ps":
            return esito()
        if "merge-base" in comando:
            return esito(0 if self.unito else 1)
        if "merge-tree" in comando:
            return esito(1)
        if "status --porcelain" in comando:
            return esito(out=self.sporco)
        if "reflog show" in comando:
            return esito(out="ai/x@{1}")  # ramo nato nel 1970: vecchio, la regola dei rami giovani (C93) non lo tiene
        if "worktree remove" in comando:
            return esito(self.rimozione)
        if args[1:3] in (["branch", "-d"], ["branch", "-D"]):
            return esito(self.cancella)
        return esito(1)


@mock.patch.object(prl.sessione_attiva, "eventi_recenti", return_value=False)
class PuliziaRami(unittest.TestCase):
    def passo(self, finto, applica=True):
        return prl.passo(Path("/tmp"), esegui=finto, applica=applica)

    def test_riferimento_mancante_e_rami_illeggibili(self, _):
        mancante = mock.Mock(return_value=esito(1))
        self.assertIn("non trovato", prl.passo(Path("/tmp"), esegui=mancante)[0])
        def senza_rami(args, **kw):
            return esito(1 if "branch --format" in " ".join(args) else 0)
        self.assertIn("non riesco a leggere", prl.passo(Path("/tmp"), esegui=senza_rami)[0])

    def test_ramo_non_di_pr_e_ramo_con_lavoro_restano(self, _):
        self.assertEqual(self.passo(FintoGit(["main", "feature/x"])), [])
        self.assertEqual(self.passo(FintoGit(["ai/x"], unito=False)), [])

    def test_ramo_unito_si_cancella_o_git_rifiuta(self, _):
        self.assertIn("Cancellato", self.passo(FintoGit(["ai/x"]))[0])
        self.assertIn("non lo cancella", self.passo(FintoGit(["ai/x"], cancella=1))[0])
        self.assertIn("Toglierei il ramo", self.passo(FintoGit(["ai/x"]), applica=False)[0])

    def test_cartella_di_lavoro_del_ramo(self, _):
        wt = "worktree /altra\nbranch refs/heads/ai/x\n"
        sporca = self.passo(FintoGit(["ai/x"], worktree=wt, sporco=" M file"))
        self.assertIn("non è pulita", sporca[0])
        prova = self.passo(FintoGit(["ai/x"], worktree=wt), applica=False)
        self.assertIn("Toglierei la cartella /altra", prova[0])
        rifiutata = self.passo(FintoGit(["ai/x"], worktree=wt, rimozione=1))
        self.assertIn("non riesco a togliere la cartella", rifiutata[0])
        fatta = self.passo(FintoGit(["ai/x"], worktree=wt))
        self.assertEqual(fatta[0], "Tolta la cartella /altra.")

    def test_pr_unita_con_remoto_sparito(self, _):
        info = esito(out="[gone]|abc")
        with mock.patch.object(prl, "_git", return_value=info):
            pr = esito(out=json.dumps([{"headRefOid": "abc"}]))
            self.assertTrue(prl._pr_unita("claude/x", Path("."), mock.Mock(return_value=pr)))
            self.assertFalse(prl._pr_unita("claude/x", Path("."), mock.Mock(side_effect=OSError)))


class Rilancio(unittest.TestCase):
    def test_processo_vivo(self):
        self.assertIsNone(rilancio._processo_vivo(None))
        for errore, atteso in ((ProcessLookupError, False), (PermissionError, True), (OSError, None)):
            with mock.patch.object(rilancio.os, "kill", side_effect=errore):
                self.assertIs(rilancio._processo_vivo(5), atteso)

    def test_progetto_e_eventi_con_righe_rotte(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            (runs / "s").mkdir()
            progetto = runs / "progetto"
            progetto.mkdir()
            (runs / "s" / "events.jsonl").write_text("rotta\n" + json.dumps(
                {"phase": "session_start", "project_path": str(progetto)}) + "\n")
            self.assertEqual(rilancio.progetto_della_sessione(runs, "s"), progetto)
            self.assertEqual(len(rilancio._eventi(runs, "s")), 1)
            with mock.patch.object(Path, "open", side_effect=OSError):
                self.assertIsNone(rilancio.progetto_della_sessione(runs, "s"))
            with mock.patch.object(Path, "read_text", side_effect=OSError):
                self.assertEqual(rilancio._eventi(runs, "s"), [])


if __name__ == "__main__":
    unittest.main()
