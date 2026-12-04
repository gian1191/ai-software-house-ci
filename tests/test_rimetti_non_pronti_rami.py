"""Copertura di tools/rimetti_non_pronti.py: gh e osascript assenti, righe attive, main."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import rimetti_non_pronti as rnp


class AiutiTest(unittest.TestCase):
    def test_righe_attive_senza_commenti_e_vuote(self):
        self.assertEqual(rnp.righe_attive(["a", "  ", "# b", " c "]), ["a", "c"])

    def test_pr_aperte_gh_assente_o_fallito_o_numero(self):
        self.assertIsNone(rnp.pr_aperte(Path("."), mock.Mock(side_effect=FileNotFoundError)))
        self.assertIsNone(rnp.pr_aperte(Path("."), mock.Mock(return_value=mock.Mock(returncode=1, stdout="3"))))
        self.assertEqual(rnp.pr_aperte(Path("."), mock.Mock(return_value=mock.Mock(returncode=0, stdout="3\n"))), 3)

    def test_notifica_senza_osascript_non_fa_errori(self):
        rnp.notifica_mac("ciao", mock.Mock(side_effect=FileNotFoundError))

    def test_notifica_con_virgolette_scappate(self):
        esegui = mock.Mock()
        rnp.notifica_mac('di "prova"', esegui)
        self.assertIn('"di \\"prova\\""', esegui.call_args.args[0][2])


class GiroMainTest(unittest.TestCase):
    def test_senza_fila(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(rnp.giro(Path(tmp)), ["Nessuna fila."])

    def test_main_stampa_l_esito(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(rnp.main(["--pausa", "--cwd", tmp]), 0)
        self.assertEqual(uscita.getvalue().strip(), "Nessuna fila.")


if __name__ == "__main__":
    unittest.main()
