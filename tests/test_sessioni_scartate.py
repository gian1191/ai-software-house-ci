"""Test per tools/sessioni_scartate.py."""

import tempfile
import unittest
from pathlib import Path

from tools.sessioni_scartate import elenco, marca


class SessioniScartateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_elenco_ignora_commenti_e_righe_vuote(self):
        file_scartate = self.tmp_path / "sessioni-scartate.txt"
        file_scartate.write_text(
            "# commento\n"
            "sess1\n"
            "\n"
            "sess2\n"
            "  # altro commento\n"
            "sess3\n",
            encoding="utf-8",
        )

        risultato = elenco(file_scartate)
        self.assertEqual(risultato, {"sess1", "sess2", "sess3"})

    def test_elenco_file_mancante_restituisce_set_vuoto(self):
        file_inesistente = self.tmp_path / "non-esiste.txt"
        risultato = elenco(file_inesistente)
        self.assertEqual(risultato, set())

    def test_marca_cambia_solo_scartate_non_approvate(self):
        sessioni = [
            {"session": "sess1", "status": "non approvata"},
            {"session": "sess2", "status": "errore"},
            {"session": "sess3", "status": "interrotta"},
            {"session": "sess4", "status": "interrotta?"},
            {"session": "sess5", "status": "approvata"},
            {"session": "sess6", "status": "in corso"},
            {"session": "sess7", "status": "non approvata"},  # non scartata
        ]
        scartate = {"sess1", "sess2", "sess3", "sess4", "sess5"}

        risultato = marca(sessioni, scartate)

        # Le prime 4 sono scartate e con status da chiudere -> diventano "chiusa"
        self.assertEqual(risultato[0]["status"], "chiusa")
        self.assertEqual(risultato[1]["status"], "chiusa")
        self.assertEqual(risultato[2]["status"], "chiusa")
        self.assertEqual(risultato[3]["status"], "chiusa")
        # sess5 è scartata ma status "approvata" -> resta "approvata"
        self.assertEqual(risultato[4]["status"], "approvata")
        # sess6 è scartata? No, non è in scartate -> resta "in corso"
        self.assertEqual(risultato[5]["status"], "in corso")
        # sess7 non è scartata -> resta "non approvata"
        self.assertEqual(risultato[6]["status"], "non approvata")

    def test_marca_non_muta_lista_originale(self):
        sessioni = [
            {"session": "sess1", "status": "non approvata"},
            {"session": "sess2", "status": "approvata"},
        ]
        scartate = {"sess1"}
        originale_sess1_status = sessioni[0]["status"]

        marca(sessioni, scartate)

        self.assertEqual(sessioni[0]["status"], originale_sess1_status)

    def test_marca_senza_scartate_usa_elenco(self):
        # Crea la struttura di cartelle corretta: runs/cotti-ordini/sessioni-scartate.txt
        runs_dir = self.tmp_path / "runs" / "cotti-ordini"
        runs_dir.mkdir(parents=True, exist_ok=True)
        file_scartate = runs_dir / "sessioni-scartate.txt"
        file_scartate.write_text("sess1\nsess2\n", encoding="utf-8")

        sessioni = [
            {"session": "sess1", "status": "non approvata"},
            {"session": "sess2", "status": "errore"},
            {"session": "sess3", "status": "non approvata"},
        ]

        # Patch temporaneo di RADICE per usare la cartella temporanea
        import tools.sessioni_scartate as mod
        radice_originale = mod.RADICE
        try:
            mod.RADICE = self.tmp_path
            risultato = marca(sessioni)
        finally:
            mod.RADICE = radice_originale

        self.assertEqual(risultato[0]["status"], "chiusa")
        self.assertEqual(risultato[1]["status"], "chiusa")
        self.assertEqual(risultato[2]["status"], "non approvata")


if __name__ == "__main__":
    unittest.main()
