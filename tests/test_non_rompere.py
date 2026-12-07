import unittest
from unittest import mock

from tools import non_rompere


class TestNonRompere(unittest.TestCase):
    def test_simboli_tolti(self):
        self.assertEqual(non_rompere.simboli_tolti("def a(): pass\ndef b(): pass\ndef _c(): pass", "def a(): pass"), {"b"})

    def test_simboli_sintassi_rotta(self):
        self.assertEqual(non_rompere.nomi_primo_livello("def ("), set())

    def test_ancora_usati(self):
        files = {"tools/x.py": "def b(): pass", "tools/y.py": "x.b()", "tools/z.py": "niente"}
        self.assertEqual(non_rompere.ancora_usati("b", "tools/x.py", files), ["tools/y.py"])

    def test_parola_comune_senza_il_modulo_non_conta(self):
        files = {"tools/x.py": "", "tools/y.py": "prossima = 1  # pronta", "tools/z.py": "from tools.x import pronta"}
        self.assertEqual(non_rompere.ancora_usati("prossima", "tools/x.py", files), [])
        self.assertEqual(non_rompere.ancora_usati("pronta", "tools/x.py", files), ["tools/z.py"])

    def test_prove_nette(self):
        self.assertEqual(non_rompere.prove_nette({"t": "def test_a(): pass\ndef test_b(): pass"}, {"t": "def test_a(): pass"}), -1)
        self.assertEqual(non_rompere.prove_nette({"t": ""}, {"t": "    def test_a(self): pass"}), 1)

    def test_dipendenti(self):
        files = {"tools/base.py": "", "tools/uso.py": "from tools import base\n", "tools/altro.py": "x=1",
                 "tests/test_uso.py": "from tools import uso", "tests/test_altro.py": "from tools import altro"}
        self.assertEqual(non_rompere.dipendenti(["tools/base.py"], files), ["test_uso"])
        self.assertEqual(non_rompere.dipendenti(["tests/test_uso.py", "README.md"], files), [])

    def test_main_riferimento_non_valido(self):
        self.assertEqual(non_rompere.main("a b"), 2)

    def test_main_esiti(self):
        with mock.patch.object(non_rompere, "problemi", return_value=[]), mock.patch.object(non_rompere, "prove_dipendenti", return_value=[]):
            self.assertEqual(non_rompere.main("origin/main"), 0)
        with mock.patch.object(non_rompere, "problemi", return_value=["x"]), mock.patch.object(non_rompere, "prove_dipendenti", return_value=[]):
            self.assertEqual(non_rompere.main("origin/main"), 1)
        with mock.patch.object(non_rompere, "problemi", return_value=[]), mock.patch.object(non_rompere, "prove_dipendenti", return_value=["a"]), \
                mock.patch.object(non_rompere.subprocess, "run", return_value=mock.Mock(returncode=1)):
            self.assertEqual(non_rompere.main("origin/main"), 1)

    def test_problemi_su_repo_reale_non_esplode(self):
        self.assertIsInstance(non_rompere.problemi("HEAD"), list)


if __name__ == "__main__":
    unittest.main()
