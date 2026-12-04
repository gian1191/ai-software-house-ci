"""Copertura di tools/stati_sessione.py: stato iniziale, stato sconosciuto, file rotto, errore di scrittura."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import stati_sessione as ss


class CambiaTest(unittest.TestCase):
    def test_da_vuoto_parte_da_in_corso(self):
        nuovo = ss.cambia(None, "approvata", "", "t")
        self.assertEqual(nuovo["stato"], "approvata")
        self.assertEqual(nuovo["storico"][0]["da"], "in corso")

    def test_stato_sconosciuto(self):
        with self.assertRaisesRegex(ValueError, "stato sconosciuto"):
            ss.cambia({}, "boh", "x", "t")


class LeggiRegistraTest(unittest.TestCase):
    def test_json_non_dizionario_o_storico_non_lista(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp)
            (c / ss.NOME_FILE).write_text("[1]", encoding="utf-8")
            self.assertEqual(ss.leggi(c), {"stato": "in corso", "storico": []})
            (c / ss.NOME_FILE).write_text('{"stato": "approvata", "storico": 3}', encoding="utf-8")
            self.assertEqual(ss.leggi(c), {"stato": "approvata", "storico": []})
            (c / ss.NOME_FILE).write_text("non json", encoding="utf-8")
            self.assertEqual(ss.leggi(c)["stato"], "in corso")

    def test_errore_di_scrittura_toglie_il_temporaneo_e_rilancia(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp)
            with mock.patch.object(ss.os, "replace", side_effect=OSError("disco")):
                with self.assertRaises(OSError):
                    ss.registra(c, "approvata", "", "t")
            self.assertFalse((c / f".{ss.NOME_FILE}.tmp").exists())

    def test_ultima_causa(self):
        self.assertEqual(ss.ultima_causa({}), "")
        self.assertEqual(ss.ultima_causa({"storico": [{"causa": "perché"}]}), "perché")


if __name__ == "__main__":
    unittest.main()
