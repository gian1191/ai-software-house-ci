"""Collegamenti: controllo_utf8 in land_checks, spazio_disco in load_guard."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import controllo_utf8, land_checks, load_guard


class ControlloUtf8InLand(unittest.TestCase):
    def test_problema_file_su_un_file_solo(self):
        with tempfile.TemporaryDirectory() as cartella:
            bello = Path(cartella) / "a.py"
            bello.write_text("x = 'è'\n", encoding="utf-8")
            rotto = Path(cartella) / "b.md"
            rotto.write_bytes("perché".encode("latin-1"))
            bom = Path(cartella) / "c.json"
            bom.write_bytes(b"\xef\xbb\xbf{}")
            immagine = Path(cartella) / "d.png"
            immagine.write_bytes(b"\xff\xfe")
            self.assertIsNone(controllo_utf8.problema_file(bello))
            self.assertIn("non UTF-8", controllo_utf8.problema_file(rotto))
            self.assertEqual(controllo_utf8.problema_file(bom), "BOM all'inizio")
            self.assertIsNone(controllo_utf8.problema_file(immagine))
            self.assertIsNone(controllo_utf8.problema_file(Path(cartella) / "manca.py"))

    def test_land_segnala_i_file_toccati_con_codifica_sbagliata(self):
        with tempfile.TemporaryDirectory() as cartella:
            rotto = Path(cartella) / "b.md"
            rotto.write_bytes("perché".encode("latin-1"))
            bello = Path(cartella) / "a.md"
            bello.write_text("perché\n", encoding="utf-8")
            trovati = land_checks.utf8_findings([str(rotto), str(bello)])
        self.assertEqual(len(trovati), 1)
        self.assertEqual(trovati[0][0], str(rotto))
        self.assertIn("codifica", trovati[0][2])


class SpazioDiscoInLoadGuard(unittest.TestCase):
    def test_disco_critico_ferma_i_lavori_pesanti(self):
        with mock.patch.object(load_guard.spazio_disco, "leggi_spazio", return_value=(3.0, 228.0)):
            self.assertIn("poco spazio su disco", load_guard.disco_pieno())

    def test_disco_con_spazio_non_ferma(self):
        with mock.patch.object(load_guard.spazio_disco, "leggi_spazio", return_value=(55.0, 228.0)):
            self.assertIsNone(load_guard.disco_pieno())

    def test_attenzione_non_ferma(self):
        with mock.patch.object(load_guard.spazio_disco, "leggi_spazio", return_value=(15.0, 228.0)):
            self.assertIsNone(load_guard.disco_pieno())

    def test_busy_reason_riporta_il_disco(self):
        with mock.patch.object(load_guard.os, "getloadavg", return_value=(0.0, 0.0, 0.0)), \
                mock.patch.object(load_guard, "free_memory_percent", return_value=80), \
                mock.patch.object(load_guard.spazio_disco, "leggi_spazio", return_value=(2.0, 228.0)):
            self.assertIn("disco", load_guard.busy_reason())


if __name__ == "__main__":
    unittest.main()
