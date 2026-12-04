"""Copertura di tools/ordini_fermi.py: fila assente, ordini spariti, archiviazione e avvio."""
import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import ordini_fermi as of


class RamiTest(unittest.TestCase):
    def test_fila_assente(self):
        self.assertEqual(of.nomi_in_fila(Path("/non/esiste/fila.txt")), set())

    def test_ordine_senza_file_e_superato(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp)
            (c / "fila-stato.txt").write_text("sparito: finito Servizi non pronti\n", encoding="utf-8")
            superati, rimettere = of.piano(c, lambda p: None)
        self.assertEqual(superati, [("sparito", "il file dell'ordine non c'è più")])
        self.assertEqual(rimettere, [])

    def test_percorso_fuori_cartella_non_si_rimette(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp)
            (c / "uno.txt").write_text("x", encoding="utf-8")
            (c / "fila-stato.txt").write_text("uno: finito Servizi non pronti\n", encoding="utf-8")
            with mock.patch.object(of.pulizia_fila, "gia_in_main", return_value=(False, "")), \
                    mock.patch.object(of.percorso_sicuro, "dentro", side_effect=ValueError("fuori")):
                self.assertEqual(of.piano(c, lambda p: None), ([], []))

    def test_applica_archivia_e_rimette_in_fila(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp)
            (c / "vecchio.txt").write_text("v", encoding="utf-8")
            of._applica(c, "20260101", [("vecchio", "gia in main"), ("assente", "boh")], ["nuovo.txt"])
            self.assertFalse((c / "vecchio.txt").exists())
            self.assertTrue((c / "archivio-ordini-inutili-20260101" / "vecchio.txt").is_file())
            stato = (c / "fila-stato.txt").read_text(encoding="utf-8")
            self.assertIn("vecchio: finito", stato)
            self.assertIn("assente: finito", stato)
            self.assertIn("nuovo.txt", (c / "fila.txt").read_text(encoding="utf-8"))

    def test_avvio_come_programma(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as uscita, \
                mock.patch("pathlib.Path.cwd", return_value=Path(tmp)):
            runpy.run_module("tools.ordini_fermi", run_name="__main__")
        self.assertEqual(uscita.getvalue().strip(), "")


if __name__ == "__main__":
    unittest.main()
