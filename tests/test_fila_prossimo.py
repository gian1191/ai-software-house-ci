import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from tools import fila_prossimo as f

FILA = ["# commento", "", "a/uno.txt", "b/due.txt"]


class FilaProssimoTest(unittest.TestCase):
    def test_nome(self):
        self.assertEqual(f.nome_ordine("a/uno.txt"), "a-uno")

    def test_mai_fatto(self):
        self.assertEqual(f.prossimo(FILA, []), "a/uno.txt")

    def test_non_approvato_torna_in_fila_una_volta(self):
        stato = ["a-uno: avviato 1", "a-uno: finito 2 ⚠️ non approvato entro i cicli massimi"]
        self.assertEqual(f.prossimo(FILA, stato), "a/uno.txt")

    def test_dopo_il_secondo_tentativo_passa_oltre(self):
        stato = ["a-uno: avviato 1", "a-uno: finito 2 ⚠️ non approvato", "a-uno: avviato 3",
                 "a-uno: finito 4 ⚠️ non approvato"]
        self.assertEqual(f.prossimo(FILA, stato), "b/due.txt")

    def test_approvato_e_in_corso_non_si_rifanno(self):
        stato = ["a-uno: finito 2 ✅ approvato dopo 1 cicli", "b-due: avviato 3"]
        self.assertEqual(f.prossimo(FILA, stato), "")

    def test_saltato_resta_saltato(self):
        stato = ["a-uno: SALTATO 1 bocciato troppe volte"]
        self.assertEqual(f.prossimo(["a/uno.txt"], stato), "")

    def test_main_legge_i_file(self):
        vecchia = Path.cwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                Path("fila.txt").write_text("a/uno.txt\n")
                with contextlib.redirect_stdout(io.StringIO()) as uscita:
                    self.assertEqual(f.main(["x", "fila.txt", "stato.txt"]), 0)
                self.assertEqual(uscita.getvalue().strip(), "a/uno.txt")
                self.assertEqual(f.main(["x", "/etc/passwd", "stato.txt"]), 1)
            finally:
                os.chdir(vecchia)

    def test_main_sceglie_subito_l_ordine_interrotto(self):
        """La chiusura dell'ordine appeso avviene PRIMA di leggere lo stato: l'ordine si sceglie nello stesso giro."""
        vecchia = Path.cwd()
        chiudi_vera = f.fila_appesi.chiudi
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                Path("start_house.py").write_text("")
                Path("runs/ordini").mkdir(parents=True)
                Path("runs/ordini/fila.txt").write_text("a/uno.txt\n")
                Path("runs/ordini/stato.txt").write_text("a-uno: avviato 2026-12-01 10:00:00 tentativo 1\n")
                with mock.patch.object(f.fila_appesi, "chiudi", lambda stato: chiudi_vera(stato, viva=lambda: False)), \
                        mock.patch.object(f.servizi_fila, "pronti", return_value=True), \
                        contextlib.redirect_stdout(io.StringIO()) as uscita:
                    self.assertEqual(f.main(["x", "runs/ordini/fila.txt", "runs/ordini/stato.txt"]), 0)
                self.assertEqual(uscita.getvalue().strip(), "a/uno.txt")
                self.assertIn("Interrotta", Path("runs/ordini/stato.txt").read_text())
            finally:
                os.chdir(vecchia)


if __name__ == "__main__":
    unittest.main()
