"""Test per l'endpoint /api/sessions con sessioni scartate."""

import tempfile
import unittest
from pathlib import Path

from tools.sessioni_scartate import elenco, marca


class ApiSessioniScartateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        # Crea la struttura runs/cotti-ordini/
        self.runs_dir = self.tmp_path / "runs" / "cotti-ordini"
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_marca_con_elenco_cambia_stato_in_chiusa(self):
        # Crea il file sessioni-scartate.txt
        file_scartate = self.runs_dir / "sessioni-scartate.txt"
        file_scartate.write_text("sess1\nsess2\nsess3\n", encoding="utf-8")

        # Legge l'elenco delle sessioni scartate
        scartate = elenco(file_scartate)
        self.assertEqual(scartate, {"sess1", "sess2", "sess3"})

        # Sessioni di prova con vari stati
        sessioni = [
            {"session": "sess1", "status": "non approvata"},  # scartata + non approvata -> chiusa
            {"session": "sess2", "status": "errore"},         # scartata + errore -> chiusa
            {"session": "sess3", "status": "interrotta"},     # scartata + interrotta -> chiusa
            {"session": "sess4", "status": "non approvata"},  # non scartata -> resta non approvata
            {"session": "sess5", "status": "approvata"},      # scartata? no, non in elenco -> resta approvata
        ]

        # Applica marca
        risultato = marca(sessioni, scartate)

        # Verifica: solo le sessioni scartate con status "da chiudere" diventano "chiusa"
        self.assertEqual(risultato[0]["status"], "chiusa")   # sess1
        self.assertEqual(risultato[1]["status"], "chiusa")   # sess2
        self.assertEqual(risultato[2]["status"], "chiusa")   # sess3
        self.assertEqual(risultato[3]["status"], "non approvata")  # sess4 non scartata
        self.assertEqual(risultato[4]["status"], "approvata")      # sess5 non scartata

    def test_marca_senza_scartate_non_cambia_nulla(self):
        # File vuoto
        file_scartate = self.runs_dir / "sessioni-scartate.txt"
        file_scartate.write_text("", encoding="utf-8")

        scartate = elenco(file_scartate)
        self.assertEqual(scartate, set())

        sessioni = [
            {"session": "sess1", "status": "non approvata"},
            {"session": "sess2", "status": "errore"},
        ]

        risultato = marca(sessioni, scartate)

        # Nessuna sessione scartata -> niente cambia
        self.assertEqual(risultato[0]["status"], "non approvata")
        self.assertEqual(risultato[1]["status"], "errore")

    def test_marca_file_mancante_restituisce_set_vuoto(self):
        # File che non esiste
        file_inesistente = self.runs_dir / "non-esiste.txt"
        scartate = elenco(file_inesistente)
        self.assertEqual(scartate, set())

        sessioni = [
            {"session": "sess1", "status": "non approvata"},
        ]

        risultato = marca(sessioni, scartate)
        self.assertEqual(risultato[0]["status"], "non approvata")


if __name__ == "__main__":
    unittest.main()
