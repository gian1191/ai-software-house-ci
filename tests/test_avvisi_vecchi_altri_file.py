import unittest

from tools import avvisi_vecchi


class AvvisiVecchiTest(unittest.TestCase):
    def test_file_toccato(self):
        self.assertTrue(avvisi_vecchi.riguardano_file("tools/a.py:3: error: x", ["tools/a.py"]))

    def test_altro_file(self):
        self.assertFalse(avvisi_vecchi.riguardano_file("tools/a.py:3: error: x", ["tools/b.py"]))

    def test_output_vuoto(self):
        self.assertFalse(avvisi_vecchi.riguardano_file("", ["tools/a.py"]))

    def test_nessun_file_modificato(self):
        self.assertFalse(avvisi_vecchi.riguardano_file("tools/a.py:3: error: x", []))

    def test_solo_file_toccati_toglie_le_righe_degli_altri_file(self):
        out = "tests/old.py:18: error: x\ntools/new.py:14: error: y"
        self.assertEqual(avvisi_vecchi.solo_file_toccati(out, ["tools/new.py"]), "tools/new.py:14: error: y")

    def test_solo_file_toccati_senza_file_e_vuoto(self):
        self.assertEqual(avvisi_vecchi.solo_file_toccati("tools/a.py:1: error: x", []), "")

    def test_orchestrator_usa_la_funzione(self):
        with open("orchestrator.py", encoding="utf-8") as f:
            testo = f.read()
        self.assertIn("avvisi_vecchi.riguardano_file", testo)


if __name__ == "__main__":
    unittest.main()
