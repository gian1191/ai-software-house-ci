import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import stato_ripiego


class FintaConnessione:
    def __init__(self):
        self.dati = {}

    def execute(self, query, parametri=None):
        if parametri and len(parametri) == 2:
            self.dati[parametri[0]] = json.loads(parametri[1])
        risultato = mock.Mock()
        chiave = parametri[0] if parametri else None
        risultato.fetchone.return_value = (self.dati[chiave],) if chiave in self.dati else None
        return risultato


class TestStatoRipiego(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "sotto" / "stato.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_salva_scrive_file_e_database(self):
        con = FintaConnessione()
        stato_ripiego.salva("k", {"a": 1}, self.file, con)
        self.assertEqual(json.loads(self.file.read_text()), {"a": 1})
        self.assertEqual(con.dati["k"], {"a": 1})

    def test_database_che_non_risponde_non_ferma_il_salvataggio(self):
        con = mock.Mock()
        con.execute.side_effect = RuntimeError("database giu")
        stato_ripiego.salva("k", {"a": 1}, self.file, con)
        self.assertEqual(json.loads(self.file.read_text()), {"a": 1})

    def test_leggi_preferisce_il_database(self):
        con = FintaConnessione()
        con.dati["k"] = {"da": "db"}
        self.file.parent.mkdir(parents=True)
        self.file.write_text(json.dumps({"da": "file"}))
        self.assertEqual(stato_ripiego.leggi("k", self.file, None, con), {"da": "db"})

    def test_leggi_ripiega_sul_file(self):
        con = mock.Mock()
        con.execute.side_effect = RuntimeError("database giu")
        self.file.parent.mkdir(parents=True)
        self.file.write_text(json.dumps({"da": "file"}))
        self.assertEqual(stato_ripiego.leggi("k", self.file, None, con), {"da": "file"})

    def test_leggi_predefinito_se_manca_tutto(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(stato_ripiego.leggi("k", self.file, {"x": 0}), {"x": 0})

    def test_senza_database_url_si_usa_solo_il_file(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            stato_ripiego.salva("k", [1], self.file)
            self.assertEqual(stato_ripiego.leggi("k", self.file), [1])


if __name__ == "__main__":
    unittest.main()
