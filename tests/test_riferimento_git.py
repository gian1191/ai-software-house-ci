import unittest

from tools import riferimento_git


class RiferimentoGitTest(unittest.TestCase):
    def test_riferimenti_ordinari_passano(self):
        for ok in ("origin/main", "main", "HEAD~1", "abc123^"):
            self.assertEqual(riferimento_git.sicuro(ok), ok)

    def test_opzioni_spazi_e_vuoto_si_rifiutano(self):
        for cattivo in ("--output=x", "-U5", "main x", "a;b", ""):
            with self.assertRaises(ValueError):
                riferimento_git.sicuro(cattivo)


if __name__ == "__main__":
    unittest.main()
