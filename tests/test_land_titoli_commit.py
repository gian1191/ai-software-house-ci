import subprocess
import tempfile
import unittest

from tools.land_titoli_commit import problemi, titoli_dei_commit


def _git(cwd, *args):
    cmd = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t.it', '-c', 'commit.gpgsign=false', *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class LandTitoliCommitTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.cwd = self._dir.name
        _git(self.cwd, 'init', '-q', '-b', 'main')
        _git(self.cwd, 'commit', '-q', '--allow-empty', '-m', 'base')
        _git(self.cwd, 'checkout', '-q', '-b', 'ramo')

    def test_titoli_normali_nessun_problema(self):
        _git(self.cwd, 'commit', '-q', '--allow-empty', '-m', 'Ai-Software-House: ciclo 2')
        self.assertEqual(titoli_dei_commit('main', cwd=self.cwd), ['Ai-Software-House: ciclo 2'])
        self.assertEqual(problemi('main', cwd=self.cwd), [])

    def test_titolo_sbagliato_un_problema(self):
        _git(self.cwd, 'commit', '-q', '--allow-empty', '-m', 'SPIEGAZIONE SEMPLICE: oggi cambia')
        trovati = problemi('main', cwd=self.cwd)
        self.assertEqual(len(trovati), 1)
        self.assertEqual(trovati[0][0], 'commit')

    def test_base_non_valida_elenco_vuoto(self):
        self.assertEqual(titoli_dei_commit('a b; rm', cwd=self.cwd), [])

    def test_base_inesistente_elenco_vuoto(self):
        self.assertEqual(titoli_dei_commit('non-esiste', cwd=self.cwd), [])


if __name__ == '__main__':
    unittest.main()
