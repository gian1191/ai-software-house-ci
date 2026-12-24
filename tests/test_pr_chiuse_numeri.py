"""La coda «Pubblicazione in main» non mostra le cartelle pr-N la cui PR è chiusa o unita."""

import json
import subprocess
import unittest
from unittest import mock

from tools import claude_al_lavoro, pr_chiuse_numeri


def _gh(dati, codice=0):
    return lambda *a, **k: subprocess.CompletedProcess(a, codice, stdout=json.dumps(dati), stderr="")


class NumeriTest(unittest.TestCase):
    def setUp(self):
        pr_chiuse_numeri._cache = None

    def test_solo_le_non_aperte(self):
        dati = [{"number": 469, "state": "CLOSED"}, {"number": 538, "state": "MERGED"}, {"number": 600, "state": "OPEN"}]
        self.assertEqual(pr_chiuse_numeri.numeri(esegui=_gh(dati), ora=lambda: 1.0), {469, 538})

    def test_errore_di_gh_non_nasconde_nulla(self):
        self.assertEqual(pr_chiuse_numeri.numeri(esegui=_gh([], codice=1), ora=lambda: 1.0), set())


class CodaTest(unittest.TestCase):
    def setUp(self):
        pr_chiuse_numeri._cache = None

    def _coda(self, chiuse):
        # git mette sempre per prima la cartella principale
        elenco = "worktree /r\n\nworktree /r/work/pr-469\n\nworktree /r/work/pr-600\n\nworktree /r/work/idea"

        def git(root, *args):
            if args[:2] == ("worktree", "list"):
                return elenco
            if "rev-list" in args:
                return "1\n"
            return ""
        with mock.patch.object(claude_al_lavoro, "_git", git), \
                mock.patch.object(claude_al_lavoro, "_lock_holder", lambda root: None), \
                mock.patch.object(claude_al_lavoro.pr_da_seguire, "elenco", lambda: []), \
                mock.patch.object(claude_al_lavoro.pr_chiuse_numeri, "numeri", lambda: chiuse):
            return [q["tema"] for q in claude_al_lavoro.publishing()["coda"]]

    def test_pr_chiusa_non_in_coda(self):
        self.assertEqual(self._coda({469}), ["pr-600", "idea"])

    def test_senza_chiuse_resta_tutto(self):
        self.assertEqual(self._coda(set()), ["pr-469", "pr-600", "idea"])


if __name__ == "__main__":
    unittest.main()
