import unittest

from tools import file_citati_ordine as fc

TUTTI = {"tools/load_guard.py", "tests/test_load_guard.py", "README.md"}


class FileCitatiTest(unittest.TestCase):
    def test_trova_i_file_che_esistono(self):
        task = "Copri `tools/load_guard.py` (vedi anche tests/test_load_guard.py, non tools/inventato.py)."
        self.assertEqual(fc.citati(task, TUTTI), ["tools/load_guard.py", "tests/test_load_guard.py"])

    def test_nessun_percorso(self):
        self.assertEqual(fc.citati("niente file qui", TUTTI), [])
        self.assertEqual(fc.citati("", TUTTI), [])

    def test_limite(self):
        self.assertEqual(fc.citati("tools/load_guard.py README.md", TUTTI, limite=1), ["tools/load_guard.py"])

    def test_unisci_citati_prima_e_mai_tagliati(self):
        self.assertEqual(fc.unisci(["a.py", "b.py"], ["c.py", "a.py"], 2), ["a.py", "b.py"])
        self.assertEqual(fc.unisci(["a.py"], ["c.py", "d.py"], 3), ["a.py", "c.py", "d.py"])


if __name__ == "__main__":
    unittest.main()
