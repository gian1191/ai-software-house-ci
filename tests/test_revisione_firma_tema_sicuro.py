"""Sonar pythonsecurity:S2083 su tools/revisione_firma.py: il tema che arriva dal comando non porta fuori dalla
cartella delle revisioni, né quando si legge (verifica) né quando si scrive (scrivi)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from tools import revisione_firma as rf

CHIAVE = b"k" * 32
ESITO = {"approvato": True}


class TestTemaSicuro(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.radice = os.path.join(self.d.name, "casa")
        os.makedirs(os.path.join(self.radice, rf.CARTELLA))

    def test_tema_normale_funziona_come_prima(self):
        rf.scrivi(self.radice, "l96-lavoro", "c1", "i1", ESITO, CHIAVE)
        self.assertEqual(rf.verifica(self.radice, "l96-lavoro", "c1", "i1", CHIAVE), (True, ""))
        self.assertEqual(rf.temi_validi(self.radice, lambda t: ("c1", "i1"), CHIAVE), {"l96-lavoro"})

    def test_tema_che_esce_dalla_cartella_non_si_legge(self):
        # Un foglio firmato bene, ma fuori dalla cartella delle revisioni.
        fuori = os.path.join(self.d.name, "fuori.json")
        dati = {"versione": rf.VERSIONE, "tema": "../../fuori", "commit": "c", "impronta": "i", "esito": ESITO,
                "firma": rf.firma(CHIAVE, "../../fuori", "c", "i", ESITO)}
        Path(fuori).write_text(json.dumps(dati), encoding="utf-8")
        for tema in ("../../fuori", "../fuori", "/etc/passwd", "a/b", ".nascosto", "", "x\ny", "a\\b"):
            with self.subTest(tema=tema):
                ok, motivo = rf.verifica(self.radice, tema, "c", "i", CHIAVE)
                self.assertFalse(ok)
                self.assertIn("tema non valido", motivo)

    def test_tema_che_esce_dalla_cartella_non_si_scrive(self):
        for tema in ("../fuori", "a/b", ".x", ""):
            with self.subTest(tema=tema), self.assertRaises(ValueError):
                rf.scrivi(self.radice, tema, "c", "i", ESITO, CHIAVE)
        self.assertFalse(os.path.exists(os.path.join(self.radice, "runs", "fuori.json")))

    def test_file_della_revisione_che_punta_fuori_non_vale(self):
        fuori = Path(self.d.name) / "vero.json"
        dati = {"versione": rf.VERSIONE, "tema": "t", "commit": "c", "impronta": "i", "esito": ESITO,
                "firma": rf.firma(CHIAVE, "t", "c", "i", ESITO)}
        fuori.write_text(json.dumps(dati), encoding="utf-8")
        os.symlink(fuori, os.path.join(self.radice, rf.CARTELLA, "t.json"))
        ok, motivo = rf.verifica(self.radice, "t", "c", "i", CHIAVE)
        self.assertFalse(ok)
        self.assertIn("tema non valido", motivo)


if __name__ == "__main__":
    unittest.main()
