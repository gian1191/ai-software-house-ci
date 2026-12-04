import unittest

from tools import squad
from tools.json_troncato import ripara_json_troncato


class JsonTroncatoTest(unittest.TestCase):
    def test_chiude_una_lista_lasciata_aperta(self):
        testo = '{"risposte": [{"sotto_domanda": "a", "risposta": "b", "fonti": ["x"]}, {"sotto_domanda": "c", "risposta": "d'
        dati = ripara_json_troncato(testo)
        assert dati is not None
        self.assertEqual(dati["risposte"][0]["risposta"], "b")

    def test_taglia_la_chiave_senza_valore(self):
        dati = ripara_json_troncato('{"a": 1, "b":')
        self.assertEqual(dati, {"a": 1})

    def test_senza_graffa_non_c_e_nulla_da_salvare(self):
        self.assertIsNone(ripara_json_troncato("niente json qui"))

    def test_json_completo_resta_uguale(self):
        self.assertEqual(ripara_json_troncato('testo {"a": [1, 2]}'), {"a": [1, 2]})

    def test_estrai_json_usa_il_recupero(self):
        dati = squad._estrai_json('{"risposte": [{"risposta": "ok"}, {"risposta": "tag')
        self.assertEqual(dati["risposte"][0]["risposta"], "ok")


if __name__ == "__main__":
    unittest.main()
