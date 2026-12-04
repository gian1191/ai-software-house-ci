"""La pagina può segnalare i suoi errori: finiscono in una riga del registro, solo se la richiesta arriva dall'ufficio."""

import json
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import tests.test_office_rilancia as rilancia


class TestErrorePagina(rilancia.TestOfficeRilancia):
    """Riusa il server di prova delle prove del rilancio (le sue prove qui sono tolte)."""

    @unittest.skip("Test ereditato non pertinente")
    def test_senza_intestazione_e_rifiutata(self):
        pass

    @unittest.skip("Test ereditato non pertinente")
    def test_nome_con_percorso_e_rifiutato(self):
        pass

    @unittest.skip("Test ereditato non pertinente")
    def test_sessione_non_ferma_non_si_rilancia(self):
        pass

    def manda(self, corpo, intestazioni):
        porta = self.server.server_address[1]
        richiesta = urllib.request.Request(f"http://127.0.0.1:{porta}/api/errore-pagina", data=json.dumps(corpo).encode(),
                                           headers=intestazioni, method="POST")
        try:
            return urllib.request.urlopen(richiesta, timeout=5).status
        except urllib.error.HTTPError as err:
            return err.code

    def registro(self):
        return Path(self.tmp.name) / "errori-pagina.log"

    def test_l_errore_finisce_nel_registro(self):
        codice = self.manda({"messaggio": "x non è definito", "file": "claude_sala.js", "riga": "12"},
                            {"X-Ufficio": "1", "User-Agent": "iPhone di prova"})
        self.assertEqual(codice, 200)
        riga = json.loads(self.registro().read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual((riga["messaggio"], riga["file"], riga["telefono"]), ("x non è definito", "claude_sala.js", "iPhone di prova"))

    def test_senza_intestazione_dell_ufficio_e_rifiutato(self):
        self.assertEqual(self.manda({"messaggio": "x"}, {}), 400)
        self.assertFalse(self.registro().exists())


if __name__ == "__main__":
    unittest.main()
