import unittest

from tools.office_i18n_controllo import chiavi_mancanti
from tools.office_i18n_dizionario import dizionario


class ChiaviMancantiTest(unittest.TestCase):
    def test_dizionario_reale_completo(self):
        self.assertEqual(chiavi_mancanti(dizionario()), [])

    def test_chiave_solo_in_italiano(self):
        diz = {"it": {"a": "A", "b": "B"}, "en": {"a": "A"}}
        self.assertEqual(chiavi_mancanti(diz), ["b"])

    def test_chiave_solo_in_inglese(self):
        diz = {"it": {"a": "A"}, "en": {"a": "A", "c": "C"}}
        self.assertEqual(chiavi_mancanti(diz), ["c"])

    def test_testo_vuoto_o_bianco(self):
        diz = {"it": {"a": "", "b": "B"}, "en": {"a": "A", "b": "   "}}
        self.assertEqual(chiavi_mancanti(diz), ["a", "b"])

    def test_risultato_ordinato_e_senza_doppioni(self):
        diz = {"it": {"z": "", "a": "A"}, "en": {"z": "", "m": "M"}}
        self.assertEqual(chiavi_mancanti(diz), ["a", "m", "z"])

    def test_dizionario_vuoto(self):
        self.assertEqual(chiavi_mancanti({}), [])


if __name__ == "__main__":
    unittest.main()
