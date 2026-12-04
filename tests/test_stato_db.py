import json
import unittest

from tools import stato_db


class FintaConnessione:
    def __init__(self):
        self.dati = {}

    def execute(self, sql, params=None):
        if sql.startswith("INSERT"):
            self.dati[params[0]] = params[1]
        elif sql.startswith("SELECT"):
            valore = self.dati.get(params[0])
            self._riga = None if valore is None else (json.loads(valore),)
            return self
        return self

    def fetchone(self):
        return self._riga


class TestStatoDb(unittest.TestCase):
    def test_scrivi_e_rileggi(self):
        con = FintaConnessione()
        stato_db.imposta("prova", {"a": 1}, connessione=con)
        self.assertEqual(stato_db.leggi("prova", connessione=con), {"a": 1})

    def test_chiave_mancante_da_il_predefinito(self):
        self.assertEqual(stato_db.leggi("no", predefinito=7, connessione=FintaConnessione()), 7)


if __name__ == "__main__":
    unittest.main()
