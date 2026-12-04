"""Copertura di tools/sblocca_attese.py: git muto, dipendenze non risolte, esito vuoto, main()."""
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import fila_casa, sblocca_attese as sa


class LogMainTest(unittest.TestCase):
    def test_git_risponde(self):
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=0, stdout="titolo\n")):
            self.assertEqual(sa.log_di_main(Path(".")), "titolo\n")

    def test_git_fallisce_o_scade(self):
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=1, stdout="x")):
            self.assertEqual(sa.log_di_main(Path(".")), "")
        for errore in (OSError("no"), subprocess.TimeoutExpired("git", 1)):
            with mock.patch.object(subprocess, "run", side_effect=errore):
                self.assertEqual(sa.log_di_main(Path(".")), "")


class AiutiTest(unittest.TestCase):
    def test_gia_eseguito_solo_se_ha_cartella_e_c_e_nello_stato(self):
        self.assertIsNone(sa.gia_eseguito("semplice.txt", {}))
        nome = fila_casa.nome_ordine("cart/uno.txt")
        self.assertEqual(sa.gia_eseguito("cart/uno.txt", {nome: "ok"}), "cart/uno.txt")
        self.assertIsNone(sa.gia_eseguito("cart/due.txt", {nome: "ok"}))

    def test_ultimo_esito(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sa.ultimo_esito(Path(tmp)), "")
            cartella = Path(tmp) / "runs" / fila_casa.CARTELLA
            cartella.mkdir(parents=True)
            (cartella / sa.STATO).write_text("\n  \n", encoding="utf-8")
            self.assertEqual(sa.ultimo_esito(Path(tmp)), "")
            (cartella / sa.STATO).write_text("prima\nultima\n\n", encoding="utf-8")
            self.assertEqual(sa.ultimo_esito(Path(tmp)), "ultima")


class SbloccaRamiTest(unittest.TestCase):
    def _runs(self, tmp, fila):
        runs = Path(tmp) / "runs"
        cartella = runs / fila_casa.CARTELLA
        cartella.mkdir(parents=True)
        (cartella / "fila.txt").write_text(fila, encoding="utf-8")
        return runs

    def test_senza_fila_non_sblocca_niente(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sa.sblocca(Path(tmp) / "runs", ""), [])

    def test_salta_blocchi_a_mano_senza_dipendenze_e_dipendenze_non_risolte(self):
        fila = ("# a.txt (IN ATTESA: dopo x) BLOCCATO-FINO-OK-TITOLARE)\n"
                "# b.txt (IN ATTESA: niente di chiaro)\n"
                "# c.txt (IN ATTESA: dopo y)\n")
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._runs(tmp, fila)
            with mock.patch.object(sa, "dipendenze", side_effect=lambda t: [] if "niente" in t else ["y"]), \
                    mock.patch.object(sa, "risolvi", return_value=None):
                self.assertEqual(sa.sblocca(runs, ""), [])

    def test_ordine_gia_partito_o_bozza_non_si_sblocca(self):
        fila = "# a.txt (IN ATTESA: dopo x)\n# b.txt (IN ATTESA: dopo x)\n"
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._runs(tmp, fila)
            stato = {fila_casa.nome_ordine("a.txt"): "ok"}
            with mock.patch.object(fila_casa, "leggi_stato", return_value=stato), \
                    mock.patch.object(sa, "da_completare", return_value=True):
                self.assertEqual(sa.sblocca(runs, ""), [])

    def test_dipendenze_non_in_main_non_sbloccano(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = self._runs(tmp, "# a.txt (IN ATTESA: dopo x)\n")
            with mock.patch.object(sa, "dipendenze", return_value=["x"]), \
                    mock.patch.object(sa, "risolvi", return_value="x.txt"), \
                    mock.patch.object(sa, "in_main", return_value=False):
                self.assertEqual(sa.sblocca(runs, ""), [])


class MainTest(unittest.TestCase):
    def test_main_in_prova_e_vera(self):
        with mock.patch.object(sa, "log_di_main", return_value=""), \
                mock.patch.object(sa, "sblocca", return_value=["a.txt"]) as sblocca, \
                mock.patch.object(sa, "scrivi_stato", return_value="esito") as stato, \
                redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sa.main(["--prova"]), 0)
            self.assertEqual(sa.main([]), 0)
        self.assertTrue(sblocca.call_args_list[0].args[2])
        self.assertFalse(sblocca.call_args_list[1].args[2])
        self.assertEqual(stato.call_count, 2)
        self.assertEqual(uscita.getvalue().split(), ["esito", "esito"])

    def test_main_usa_gli_argomenti_di_sistema(self):
        with mock.patch.object(sa, "log_di_main", return_value=""), \
                mock.patch.object(sa, "sblocca", return_value=[]) as sblocca, \
                mock.patch.object(sa, "scrivi_stato", return_value="ok"), \
                mock.patch("sys.argv", ["x", "--prova"]), redirect_stdout(io.StringIO()):
            sa.main()
        self.assertTrue(sblocca.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
