import os
import tempfile
import unittest

from tools import trova_eseguibile as t


class TrovaEseguibileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def crea(self, nome, eseguibile=True, cartella=None):
        percorso = os.path.join(cartella or self.dir, nome)
        with open(percorso, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n")
        os.chmod(percorso, 0o755 if eseguibile else 0o644)
        return percorso

    def test_trovato(self):
        p = self.crea("zzz")
        self.assertEqual(t.cercare_in("zzz", [self.dir]), p)

    def test_non_eseguibile(self):
        self.crea("zzz", eseguibile=False)
        self.assertIsNone(t.cercare_in("zzz", [self.dir]))

    def test_assente(self):
        self.assertIsNone(t.cercare_in("zzz", [self.dir]))

    def test_path_prima_dei_posti_soliti(self):
        home = os.path.join(self.dir, "home")
        os.makedirs(home + "/.local/bin")
        self.crea("zzz", cartella=home + "/.local/bin")
        p = self.crea("zzz")
        self.assertEqual(t.trova("zzz", self.dir, home), p)
        self.assertEqual(t.trova("zzz", "", home), home + "/.local/bin/zzz")

    def test_errore_chiaro(self):
        self.assertIn("claude", t.errore_chiaro("claude"))


if __name__ == "__main__":
    unittest.main()
