"""Copertura di tools/pulizia_non_pronti.py: ordine sparito, PR unita, gh assente, registro e main."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import pulizia_non_pronti as pnp


class MotivoTest(unittest.TestCase):
    def test_file_dell_ordine_sparito(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pnp.motivo_inutile(Path(tmp), "manca.txt", lambda p: None, lambda n: None),
                             "il file dell'ordine non c'è più")

    def test_pr_gia_unita(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "rilavora-pr-12.txt").write_text("x", encoding="utf-8")
            motivo = pnp.motivo_inutile(Path(tmp), "rilavora-pr-12.txt", lambda p: None, lambda n: "MERGED")
        self.assertEqual(motivo, "la PR 12 è già unita in main")


class DaTogliereTest(unittest.TestCase):
    def test_senza_fila_non_c_e_niente(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pnp.da_togliere(Path(tmp), [], lambda p: None, lambda n: None), [])

    def test_salta_commenti_doppioni_e_ordini_a_posto(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            (cartella / "fila.txt").write_text("# commento\n\nuno.txt\nuno.txt\ndue.txt\n", encoding="utf-8")
            stato = ["uno: finito ❌ errore", "due: finito ok"]
            trovati = pnp.da_togliere(cartella, stato, lambda p: None, lambda n: None)
        self.assertEqual(trovati, [("uno.txt", "il file dell'ordine non c'è più")])


class StatoGhTest(unittest.TestCase):
    def test_stato_letto(self):
        esegui = mock.Mock(return_value=mock.Mock(returncode=0, stdout="MERGED\n"))
        self.assertEqual(pnp._stato_pr_gh(Path("."), esegui)(7), "MERGED")

    def test_gh_che_fallisce_o_manca(self):
        esegui = mock.Mock(return_value=mock.Mock(returncode=1, stdout=""))
        self.assertIsNone(pnp._stato_pr_gh(Path("."), esegui)(7))
        self.assertIsNone(pnp._stato_pr_gh(Path("."), mock.Mock(side_effect=FileNotFoundError))(7))


class PassoMainTest(unittest.TestCase):
    def test_passo_applica_e_registra_con_la_funzione_predefinita(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            cartella = pnp.cartella_ordini(cwd / "runs")
            cartella.mkdir(parents=True)
            (cartella / "fila.txt").write_text("uno.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text("uno: finito ❌ errore\n", encoding="utf-8")
            with mock.patch("tools.pulizia_automatica.registra") as registra, \
                    mock.patch.object(pnp.pulizia_fila, "_applica", return_value={"uno.txt"}):
                righe = pnp.passo(cwd, "20260101", applica=True, leggi=lambda p: None, stato_pr=lambda n: None)
        self.assertEqual(len(righe), 1)
        self.assertIn("Tolgo l'ordine uno.txt", righe[0])
        registra.assert_called_once_with(cwd, righe)

    def test_main_senza_ordini(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(pnp.main(["--cwd", tmp]), 0)
        self.assertEqual(uscita.getvalue().strip(), "Nessun ordine da togliere.")

    def test_main_stampa_le_righe(self):
        with mock.patch.object(pnp, "passo", return_value=["Toglierei x", "Toglierei y"]), \
                redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(pnp.main(["--esegui", "--cwd", os.getcwd()]), 0)
        self.assertEqual(uscita.getvalue().strip(), "Toglierei x\nToglierei y")


if __name__ == "__main__":
    unittest.main()
