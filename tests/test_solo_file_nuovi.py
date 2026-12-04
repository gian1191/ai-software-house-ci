import unittest

from tools import solo_file_nuovi

ORDINE = "PARTE TECNICA: crea SOLO tools/a.py e tests/test_a.py. Non modificare altri file. Riusa tools/b.py."


class SoloFileNuoviTest(unittest.TestCase):
    def test_ordine_crea_solo(self):
        self.assertEqual(solo_file_nuovi.ammessi(ORDINE), {"tools/a.py", "tests/test_a.py"})

    def test_include_i_file_elencati_come_nuovo_file(self):
        task = "crea SOLO due file nuovi. Non modificare altri file. NUOVO FILE: tests/test_x.py"
        self.assertEqual(solo_file_nuovi.ammessi(task), {"tests/test_x.py"})

    def test_ordine_senza_divieto_non_limita(self):
        self.assertIsNone(solo_file_nuovi.ammessi("crea SOLO tools/a.py"))
        self.assertIsNone(solo_file_nuovi.ammessi("modifica tools/b.py. Non modificare altri file."))
        self.assertIsNone(solo_file_nuovi.ammessi(""))

    def test_messaggio_cita_file_e_regola(self):
        testo = solo_file_nuovi.messaggio("tools/b.py", {"tools/a.py"})
        self.assertIn("tools/b.py", testo)
        self.assertIn("tools/a.py", testo)
        self.assertIn("SEARCH vuoto", testo)


if __name__ == "__main__":
    unittest.main()
