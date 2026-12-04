import unittest

from tools import riscrittura_sicura as r

VECCHIO = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"


class TestDefinizioniPerse(unittest.TestCase):
    def test_funzione_sparita(self):
        self.assertEqual(r.definizioni_perse(VECCHIO, "def a():\n    return 1\n"), ["b"])

    def test_tutto_presente(self):
        self.assertEqual(r.definizioni_perse(VECCHIO, VECCHIO + "\n\ndef c():\n    return 3\n"), [])

    def test_sintassi_rotta_non_conta(self):
        self.assertEqual(r.definizioni_perse(VECCHIO, "def a(:\n"), [])

    def test_messaggio_cita_file_e_nomi(self):
        m = r.messaggio_perse("tools/x.py", ["b", "c"])
        self.assertIn("tools/x.py", m)
        self.assertIn("b, c", m)


if __name__ == "__main__":
    unittest.main()
