import json
import tempfile
import unittest
from pathlib import Path

from tools import revisore_stato


class TestRevisoreStato(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_scrive_e_legge_lo_stato(self):
        self.assertTrue(revisore_stato.scrivi_stato(self.radice, "prova", "in corso"))
        dati = revisore_stato.leggi_stato(self.radice)
        self.assertEqual(dati["tema"], "prova")
        self.assertEqual(dati["stato"], "in corso")

    def test_stato_o_tema_non_validi_sono_rifiutati(self):
        self.assertFalse(revisore_stato.scrivi_stato(self.radice, "prova", "boh"))
        self.assertFalse(revisore_stato.scrivi_stato(self.radice, "../x", "in corso"))
        self.assertEqual(revisore_stato.leggi_stato(self.radice), {})

    def test_ultimi_esiti_leggono_i_file_firmati(self):
        cartella = self.radice / "runs" / "revisioni"
        cartella.mkdir(parents=True)
        (cartella / "tema-a.json").write_text(
            json.dumps({"tema": "tema-a", "esito": {"approvato": True, "feedback": "ok"}}),
            encoding="utf-8",
        )
        (cartella / "rotto.json").write_text("{", encoding="utf-8")
        esiti = revisore_stato.ultimi_esiti(self.radice)
        self.assertEqual(len(esiti), 1)
        self.assertTrue(esiti[0]["approvato"])


if __name__ == "__main__":
    unittest.main()
