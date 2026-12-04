import json
import unittest
import urllib.request
from pathlib import Path

import tests.test_office_rilancia as rilancia


class TestElencoFilaNellUfficio(rilancia.TestOfficeRilancia):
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

    def test_l_elenco_della_fila_arriva_all_ufficio(self):
        cartella = Path(self.tmp.name) / "cotti-ordini"
        cartella.mkdir()
        (cartella / "fila.txt").write_text("a.txt\nb.txt\n", encoding="utf-8")
        (cartella / "a.txt").write_text("SPIEGAZIONE SEMPLICE: cambia il colore. Poi il resto.", encoding="utf-8")
        porta = self.server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/fila", timeout=5) as risposta:
            voci = json.load(risposta)
        self.assertEqual([v["nome"] for v in voci], ["a", "b"])
        self.assertEqual(voci[0]["descrizione"], "cambia il colore")
        self.assertEqual(voci[0]["stato"], "in coda")
