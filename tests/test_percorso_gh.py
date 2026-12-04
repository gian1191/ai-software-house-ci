import unittest

from tools import percorso_gh


class CompletaTest(unittest.TestCase):
    def test_aggiunge_in_coda(self):
        self.assertEqual(percorso_gh.completa("/usr/bin:/bin"), "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin")

    def test_non_duplica(self):
        self.assertEqual(percorso_gh.completa("/opt/homebrew/bin:/usr/bin"), "/opt/homebrew/bin:/usr/bin:/usr/local/bin")

    def test_vuoto(self):
        self.assertEqual(percorso_gh.completa(""), "/opt/homebrew/bin:/usr/local/bin")

    def test_idempotente(self):
        uno = percorso_gh.completa("/usr/bin")
        self.assertEqual(percorso_gh.completa(uno), uno)


if __name__ == "__main__":
    unittest.main()
