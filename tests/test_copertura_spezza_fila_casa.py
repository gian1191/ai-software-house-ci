import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import fila_casa, spezza_dopo_bocciature as sb


class TestSpezza(unittest.TestCase):
    def test_nessuna_riga_per_il_nome(self):
        self.assertFalse(sb._ultima_riga_approvata("x", ["y: finito ✅"]))

    def test_come_script_stampa_le_azioni(self):
        with redirect_stdout(io.StringIO()) as out:
            runpy.run_module("tools.spezza_dopo_bocciature", run_name="__main__")
        self.assertIn("azione(ordine-1): spezza", out.getvalue())


class TestFilaCasa(unittest.TestCase):
    def test_leggi_stato_salta_righe_vuote_e_senza_due_punti(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / fila_casa.CARTELLA
            cartella.mkdir(parents=True)
            (cartella / "fila-stato.txt").write_text("\n  \nsenza due punti\na: avviato 1\n")
            self.assertEqual(fila_casa.leggi_stato(Path(d)), {"a": "avviato 1"})

    def test_casa_viva(self):
        with mock.patch.object(fila_casa.subprocess, "run", return_value=mock.Mock(returncode=0)):
            self.assertTrue(fila_casa.casa_viva())
        with mock.patch.object(fila_casa.subprocess, "run", side_effect=OSError("pgrep")):
            self.assertFalse(fila_casa.casa_viva())

    def test_stato_non_riconosciuto_resta_in_coda(self):
        with mock.patch.object(fila_casa, "leggi_fila", return_value=["runs/x.txt"]), \
                mock.patch.object(fila_casa, "leggi_stato", return_value={"x": "boh"}), \
                mock.patch.object(fila_casa, "nome_ordine", return_value="x"):
            r = fila_casa.situazione(Path("."), viva=False)
        self.assertEqual(r[0]["stato"], "in coda")


if __name__ == "__main__":
    unittest.main()
