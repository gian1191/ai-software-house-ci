import unittest

from tools import modifica_per_funzione as m

BASE = '''def a():
    return 1


def b():
    return 2


def c():
    return 3
'''


class ModificaPerFunzioneTest(unittest.TestCase):
    def test_sostituisce_in_mezzo(self):
        r = m.sostituisci(BASE, "b", "def b():\n    return 20")
        self.assertEqual(r, BASE.replace("return 2\n", "return 20\n"))

    def test_decoratore(self):
        testo = "@d\ndef f():\n    pass\n\n\ndef g():\n    pass\n"
        r = m.sostituisci(testo, "f", "@e\ndef f():\n    return 1")
        self.assertEqual(r, "@e\ndef f():\n    return 1\n\n\ndef g():\n    pass\n")

    def test_metodo(self):
        testo = "class K:\n    def x(self):\n        return 1\n\n    def y(self):\n        return 2\n"
        r = m.sostituisci(testo, "K.x", "def x(self):\n    return 10")
        self.assertIn("        return 10", r)
        self.assertIn("def y(self):", r)

    def test_inesistente_aggiunge_in_coda(self):
        r = m.applica(BASE, "nuova", "def nuova():\n    return 9")
        self.assertTrue(r.endswith("\n\n\ndef nuova():\n    return 9\n"))
        self.assertIn("def a():", r)

    def test_errore_di_sintassi(self):
        self.assertIsNone(m.sostituisci(BASE, "b", "def b(:\n    return"))
        self.assertIsNone(m.applica(BASE, "b", "def b(:"))

    def test_file_non_python(self):
        self.assertIsNone(m.trova("questo non è python (", "b"))


if __name__ == "__main__":
    unittest.main()
