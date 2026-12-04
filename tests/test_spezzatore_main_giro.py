"""Copertura di tools/spezzatore.py: rami di giro() (nome non valido, file sparito), _motivo() e main()."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import spezzatore


class GiroRamiTest(unittest.TestCase):
    def test_nome_non_valido_e_saltato(self):
        with mock.patch.object(spezzatore.percorso_sicuro, "dentro", side_effect=ValueError("fuori")):
            righe = spezzatore.giro(["../x"], Path("/tmp"), lambda n: "", usa_modello=True)
        self.assertEqual(righe, [("../x", "saltato: nome dell'ordine non valido")])

    def test_file_sparito_e_saltato(self):
        with tempfile.TemporaryDirectory() as tmp:
            righe = spezzatore.giro(["manca"], Path(tmp), lambda n: "", usa_modello=True)
        self.assertEqual(righe, [("manca", "saltato: file dell'ordine non trovato")])


class MotivoTest(unittest.TestCase):
    def test_ultime_tre_righe_dell_ordine(self):
        motivo = spezzatore._motivo(["a: 1", "b: x", "a: 2", "a: 3", "a: 4"])
        self.assertEqual(motivo("a"), "a: 2\na: 3\na: 4")

    def test_senza_righe_vale_bocciato(self):
        self.assertEqual(spezzatore._motivo(["b: x"])("a"), "bocciato")


class MainTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.addCleanup(os.chdir, self._cwd)

    def test_main_stampa_e_registra_gli_ordini_spezzati(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            Path("ordini").mkdir()
            Path("stato.txt").write_text("vecchio: spezzato ok\nnuovo: bocciato\n", encoding="utf-8")
            esiti = [("nuovo", "spezzato in 2 ordini"), ("altro", "non spezzato (boh)")]
            with mock.patch.object(spezzatore.da_spezzare_elenco, "da_spezzare", return_value=["vecchio", "nuovo"]), \
                    mock.patch.object(spezzatore, "con_file", side_effect=lambda nomi, c: nomi) as con_file, \
                    mock.patch.object(spezzatore, "giro", return_value=esiti) as giro, \
                    mock.patch.object(spezzatore.spezzatore_tetto, "registra") as registra, \
                    redirect_stdout(io.StringIO()) as uscita:
                self.assertEqual(spezzatore.main(["x", "--modello", "ordini", "stato.txt"]), 0)
            con_file.assert_called_once()
            self.assertEqual(con_file.call_args.args[0], ["nuovo"])
            self.assertTrue(giro.call_args.args[3])  # usa il modello
            registra.assert_called_once()
            self.assertIn("nuovo: spezzato in 2 ordini", uscita.getvalue())
            self.assertIn("altro: non spezzato (boh)", uscita.getvalue())
            self.assertIn("nuovo: spezzato spezzato in 2 ordini", Path("stato.txt").read_text(encoding="utf-8"))

    def test_main_senza_file_di_stato_e_senza_modello(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            Path("ordini").mkdir()
            with mock.patch.object(spezzatore.da_spezzare_elenco, "da_spezzare", return_value=[]), \
                    mock.patch.object(spezzatore, "giro", return_value=[]) as giro, \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(spezzatore.main(["x", "ordini", "stato.txt"]), 0)
            self.assertFalse(giro.call_args.args[3])


if __name__ == "__main__":
    unittest.main()
