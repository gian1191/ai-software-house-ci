import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import git_cruscotto_commit


def finto(codice, uscita):
    def esegui(comando, **opzioni):
        return SimpleNamespace(returncode=codice, stdout=uscita)
    return esegui


class CommitTest(unittest.TestCase):
    def test_due_righe_valide_e_una_rotta(self):
        uscita = 'abc\t100\tPrimo\nriga rotta\ndef\t200\t' + 'x' * 200 + '\n'
        voci = git_cruscotto_commit.commit(finto(0, uscita), Path('.'), ['-5'])
        self.assertEqual(len(voci), 2)
        self.assertEqual(voci[0], {'sigla': 'abc', 'quando': 100, 'titolo': 'Primo'})
        self.assertEqual(len(voci[1]['titolo']), 120)

    def test_ora_non_numerica(self):
        self.assertEqual(git_cruscotto_commit.commit(finto(0, 'abc\tieri\tTitolo'), Path('.'), []), [])

    def test_git_fallito(self):
        self.assertEqual(git_cruscotto_commit.commit(finto(1, 'abc\t100\tPrimo'), Path('.'), []), [])

    def test_tempo_scaduto(self):
        def esegui(comando, **opzioni):
            raise subprocess.TimeoutExpired(comando, 10)
        self.assertEqual(git_cruscotto_commit.commit(esegui, Path('.'), []), [])


if __name__ == '__main__':
    unittest.main()
