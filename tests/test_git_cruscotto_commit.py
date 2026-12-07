"""Test per tools/git_cruscotto_commit.py."""
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import git_cruscotto_commit as modulo


class GitCruscottoCommitTest(unittest.TestCase):
    def _git(self, *args, returncode=0, stdout="", stderr="", side_effect=None):
        def esegui(comando, **_):
            if side_effect:
                raise side_effect
            self.assertEqual(comando[:2], ['git', 'log'])
            return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)
        return esegui

    def test_due_righe_valide_e_una_rotta(self):
        stdout = (
            "abc1234\t1700000000\tPrimo commit\n"
            "def5678\t1700000001\tSecondo commit con titolo lungo che supera i centoventi caratteri "
            "aggiungendo parole extra per essere sicuri che il taglio funzioni correttamente\n"
            "riga_senza_tab\n"
        )
        esegui = self._git(stdout=stdout)
        voci = modulo.commit(esegui, Path("."), [])
        self.assertEqual(len(voci), 2)
        self.assertEqual(voci[0]['sigla'], 'abc1234')
        self.assertEqual(voci[0]['quando'], 1700000000)
        self.assertEqual(voci[0]['titolo'], 'Primo commit')
        self.assertEqual(voci[1]['sigla'], 'def5678')
        self.assertEqual(voci[1]['titolo'][:modulo.TITOLO_MAX], voci[1]['titolo'])

    def test_ora_non_numerica(self):
        stdout = "abc1234\tnon_un_numero\tCommit rotto\n"
        esegui = self._git(stdout=stdout)
        voci = modulo.commit(esegui, Path("."), [])
        self.assertEqual(voci, [])

    def test_git_fallito(self):
        esegui = self._git(returncode=128, stderr="fatal: not a git repo")
        voci = modulo.commit(esegui, Path("."), [])
        self.assertEqual(voci, [])

    def test_tempo_scaduto(self):
        esegui = self._git(side_effect=subprocess.TimeoutExpired("git", 10))
        voci = modulo.commit(esegui, Path("."), [])
        self.assertEqual(voci, [])


if __name__ == "__main__":
    unittest.main()
