import subprocess
import tempfile
import unittest

from tools.land_messaggi_git import messaggi_da


def _git(cwd, *args):
    cmd = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t.it', '-c', 'commit.gpgsign=false', *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _commit(cwd, nome, messaggio):
    with open(f'{cwd}/{nome}', 'w') as f:
        f.write(nome)
    _git(cwd, 'add', nome)
    _git(cwd, 'commit', '-q', '-m', messaggio)


class MessaggiGitTest(unittest.TestCase):
    def test_legge_solo_i_commit_dopo_la_base(self):
        with tempfile.TemporaryDirectory() as d:
            _git(d, 'init', '-q')
            _commit(d, 'a.txt', 'Primo')
            base = _git(d, 'rev-parse', 'HEAD')
            _commit(d, 'b.txt', 'Secondo')
            _commit(d, 'c.txt', 'Terzo')
            self.assertEqual(sorted(messaggi_da(base, cwd=d)), ['Secondo', 'Terzo'])

    def test_nessun_commit_nuovo(self):
        with tempfile.TemporaryDirectory() as d:
            _git(d, 'init', '-q')
            _commit(d, 'a.txt', 'Primo')
            base = _git(d, 'rev-parse', 'HEAD')
            self.assertEqual(messaggi_da(base, cwd=d), [])

    def test_base_inesistente_da_elenco_vuoto(self):
        with tempfile.TemporaryDirectory() as d:
            _git(d, 'init', '-q')
            _commit(d, 'a.txt', 'Primo')
            self.assertEqual(messaggi_da('non-esiste', cwd=d), [])


if __name__ == '__main__':
    unittest.main()
