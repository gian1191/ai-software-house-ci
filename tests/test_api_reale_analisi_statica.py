import unittest

from tools.api_reale_moduli import moduli_citati


class ApiRealeAnalisiStaticaTest(unittest.TestCase):
    def test_errore_dell_analisi_statica_cita_il_modulo(self):
        feedback = ("tools/a.py:155: giro.sposta non esiste in tools/sessioni_superate_giro.py: "
                    "scrivila o usa una funzione esistente")
        self.assertEqual(moduli_citati(feedback), ["tools.sessioni_superate_giro"])

    def test_mypy_e_analisi_statica_insieme_senza_doppioni(self):
        feedback = ('Module "tools.x" has no attribute "f"\n'
                    "t.py:9: p.g non esiste in tools/x.py: scrivila o usa una funzione esistente\n"
                    "t.py:9: p.h non esiste in tools/y.py: scrivila o usa una funzione esistente")
        self.assertEqual(moduli_citati(feedback), ["tools.x", "tools.y"])


if __name__ == "__main__":
    unittest.main()
