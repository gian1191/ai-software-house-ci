import json
import unittest

from tools.sonar_lettura_json import leggi_json


class TestLeggiJson(unittest.TestCase):
    def test_oggetto_valido(self):
        self.assertEqual(leggi_json(json.dumps({'a': 1})), {'a': 1})

    def test_testo_rotto(self):
        self.assertEqual(leggi_json('{non json'), {})

    def test_lista_non_ammessa(self):
        self.assertEqual(leggi_json('[1, 2]'), {})

    def test_tipi_inattesi(self):
        self.assertEqual(leggi_json(None), {})
        self.assertEqual(leggi_json(5), {})

    def test_testo_vuoto(self):
        self.assertEqual(leggi_json(''), {})


if __name__ == '__main__':
    unittest.main()
