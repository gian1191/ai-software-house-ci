import unittest

from tools.comandi_distruttivi_regola import decidi


class ComandiDistruttiviRegolaTest(unittest.TestCase):
    def test_comando_che_non_centra(self):
        self.assertIsNone(decidi("ls -la"))
        self.assertIsNone(decidi(None))

    def test_reset_duro_bloccato(self):
        self.assertEqual(decidi("git reset --hard origin/main")[0], "blocca")
        self.assertEqual(decidi("cd work/x && git -C . reset --hard")[0], "blocca")

    def test_reset_leggero_permesso(self):
        self.assertIsNone(decidi("git reset HEAD file.py"))

    def test_pulizia_chiede(self):
        self.assertEqual(decidi("git clean -fd")[0], "chiedi")

    def test_fermare_un_programma_chiede(self):
        self.assertEqual(decidi("kill 1234")[0], "chiedi")
        self.assertEqual(decidi("ls; pkill -f start_house")[0], "chiedi")

    def test_parola_dentro_un_testo_permessa(self):
        self.assertIsNone(decidi("grep -n 'kill' tools/a.py"))
        self.assertIsNone(decidi("echo skill"))


if __name__ == "__main__":
    unittest.main()
