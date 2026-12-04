import unittest

from tools.qa_verdetto import PROMEMORIA, ha_verdetto


class QaVerdettoTest(unittest.TestCase):
    def test_json_valido(self):
        self.assertTrue(ha_verdetto('{"approved": false, "feedback": "x"}'))

    def test_json_con_testo_intorno(self):
        self.assertTrue(ha_verdetto('Ecco: ```json\n{"approved":true}\n```'))

    def test_prosa_senza_verdetto(self):
        self.assertFalse(ha_verdetto("Il compito è verificare il lavoro dello sviluppatore."))

    def test_vuoto_e_none(self):
        self.assertFalse(ha_verdetto(""))
        self.assertFalse(ha_verdetto(None))

    def test_promemoria_chiede_json(self):
        self.assertIn("approved", PROMEMORIA)


if __name__ == "__main__":
    unittest.main()
