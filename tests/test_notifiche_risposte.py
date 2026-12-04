import unittest
import os
import tempfile
from tools.notifiche import aggiungi, risposta_elenco, risposta_azione


class TestNotificheRisposte(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.percorso = os.path.join(self.temp_dir.name, 'notifiche.json')

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_elenco_vuoto(self):
        resp = risposta_elenco(self.percorso)
        self.assertEqual(resp["da_leggere"], 0)
        self.assertEqual(resp["elenco"], [])

    def test_elenco_dopo_due_aggiungi(self):
        n1 = aggiungi(self.percorso, 'finita', 'Prima', 'Testo prima')
        n2 = aggiungi(self.percorso, 'errore', 'Seconda', 'Testo seconda')
        resp = risposta_elenco(self.percorso)
        self.assertEqual(resp["da_leggere"], 2)
        self.assertEqual(len(resp["elenco"]), 2)
        # L'ordine è dalla più recente
        self.assertEqual(resp["elenco"][0]["id"], n2["id"])
        self.assertEqual(resp["elenco"][1]["id"], n1["id"])

    def test_letta_con_id_giusto_scende_contatore(self):
        n1 = aggiungi(self.percorso, 'finita', 'Prima', 'Testo prima')
        n2 = aggiungi(self.percorso, 'errore', 'Seconda', 'Testo seconda')
        # Prima lettura
        resp = risposta_azione(self.percorso, "letta", {"id": n1["id"]})
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["da_leggere"], 1)
        # Seconda lettura
        resp = risposta_azione(self.percorso, "letta", {"id": n2["id"]})
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["da_leggere"], 0)

    def test_letta_con_id_sbagliato_da_ok_false(self):
        aggiungi(self.percorso, 'finita', 'Prima', 'Testo prima')
        resp = risposta_azione(self.percorso, "letta", {"id": "id-inesistente"})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["da_leggere"], 1)

    def test_azione_tutte(self):
        aggiungi(self.percorso, 'finita', 'Prima', 'Testo prima')
        aggiungi(self.percorso, 'errore', 'Seconda', 'Testo seconda')
        resp = risposta_azione(self.percorso, "tutte", {})
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["segnate"], 2)
        self.assertEqual(resp["da_leggere"], 0)

    def test_azione_sconosciuta(self):
        aggiungi(self.percorso, 'finita', 'Prima', 'Testo prima')
        resp = risposta_azione(self.percorso, "sconosciuta", {})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["errore"], "richiesta non valida")

    def test_corpo_non_valido(self):
        # corpo non è un dict
        resp = risposta_azione(self.percorso, "letta", "non-un-dict")
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["errore"], "richiesta non valida")
        # corpo è dict ma senza id
        resp = risposta_azione(self.percorso, "letta", {})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["errore"], "richiesta non valida")
        # corpo è dict ma id non è stringa
        resp = risposta_azione(self.percorso, "letta", {"id": 123})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["errore"], "richiesta non valida")


if __name__ == '__main__':
    unittest.main()
