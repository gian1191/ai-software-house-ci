import unittest
from unittest import mock

from tools import fix_con_prova


class TestFixConProva(unittest.TestCase):
    def test_fix_senza_prove_viene_fermato(self):
        self.assertEqual(fix_con_prova.controlla(["Correzione della fila\n\ncorpo"], ["tools/fila_casa.py"]), ["Correzione della fila"])

    def test_fix_con_prove_passa(self):
        self.assertEqual(fix_con_prova.controlla(["Fix pulsante"], ["templates/office/x.js", "tests/test_x.py"]), [])

    def test_commit_normale_passa(self):
        self.assertEqual(fix_con_prova.controlla(["Nuova pagina git"], ["tools/a.py"]), [])

    def test_esenzione_con_motivo(self):
        self.assertEqual(fix_con_prova.controlla(["Fix refuso\n\nsenza-prova: solo testo"], ["docs/a.md"]), [])

    def test_esenzione_senza_motivo_non_vale(self):
        self.assertEqual(fix_con_prova.controlla(["Fix refuso\n\nsenza-prova:"], ["docs/a.md"]), ["Fix refuso"])

    def test_main_riferimento_non_valido(self):
        self.assertEqual(fix_con_prova.main("a b;rm"), 2)

    def test_main_esiti(self):
        with mock.patch.object(fix_con_prova, "_git", side_effect=["Fix x\x00", "tools/a.py\n"]):
            self.assertEqual(fix_con_prova.main("origin/main"), 1)
        with mock.patch.object(fix_con_prova, "_git", side_effect=["Fix x\x00", "tests/t.py\n"]):
            self.assertEqual(fix_con_prova.main("origin/main"), 0)


if __name__ == "__main__":
    unittest.main()
