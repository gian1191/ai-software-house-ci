import json
import unittest
import urllib.request

import tests.test_office_rilancia as rilancia


class TestRevisioniNellUfficio(rilancia.TestOfficeRilancia):
    """Riusa il server di prova delle prove del rilancio (le sue prove qui sono saltate)."""

    @unittest.skip("Test del rilancio non pertinenti qui")
    def test_senza_intestazione_e_rifiutata(self):
        pass

    @unittest.skip("Test del rilancio non pertinenti qui")
    def test_nome_con_percorso_e_rifiutato(self):
        pass

    @unittest.skip("Test del rilancio non pertinenti qui")
    def test_sessione_non_ferma_non_si_rilancia(self):
        pass

    def test_l_elenco_delle_revisioni_arriva_all_ufficio(self):
        porta = self.server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/revisioni", timeout=5) as r:
            dati = json.loads(r.read().decode("utf-8"))
        self.assertIn("stato", dati)
        self.assertIn("esiti", dati)
        self.assertIn("in_attesa", dati)
