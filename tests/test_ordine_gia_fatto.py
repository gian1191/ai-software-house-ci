import unittest

from tools import ordine_gia_fatto

ORDINE = "PARTE TECNICA: crea SOLO i file nuovi tools/a.py e tests/test_a.py. Non modificare altri file."


class OrdineGiaFattoTest(unittest.TestCase):
    def test_file_citati(self):
        self.assertEqual(ordine_gia_fatto.file_citati(ORDINE), ["tools/a.py", "tests/test_a.py"])

    def test_tutti_presenti(self):
        self.assertTrue(ordine_gia_fatto.gia_fatto(ORDINE, lambda p: True))

    def test_uno_mancante(self):
        self.assertFalse(ordine_gia_fatto.gia_fatto(ORDINE, lambda p: p == "tools/a.py"))

    def test_nessun_file_citato(self):
        self.assertFalse(ordine_gia_fatto.gia_fatto("modifica qualcosa", lambda p: True))


if __name__ == "__main__":
    unittest.main()
