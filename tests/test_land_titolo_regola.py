import unittest

from tools.land_titolo_regola import non_ammessi, titolo_sbagliato


class LandTitoloRegolaTest(unittest.TestCase):
    def test_titolo_sbagliato_rifiutato(self):
        self.assertTrue(titolo_sbagliato('SPIEGAZIONE SEMPLICE: oggi cambia'))

    def test_con_prefisso_rifiutato(self):
        self.assertTrue(titolo_sbagliato('Ai-Software-House: SPIEGAZIONE SEMPLICE: x'))

    def test_maiuscole_e_spazi(self):
        self.assertTrue(titolo_sbagliato('  spiegazione semplice: x'))

    def test_titoli_normali_passano(self):
        self.assertEqual(non_ammessi(['Ai-Software-House: ciclo 2', 'Unione PR 12', '']), [])

    def test_frase_nel_mezzo_passa(self):
        self.assertFalse(titolo_sbagliato('Correzione lunga senza due punti vicini SPIEGAZIONE SEMPLICE: x'))

    def test_none_passa(self):
        self.assertFalse(titolo_sbagliato(None))


if __name__ == '__main__':
    unittest.main()
