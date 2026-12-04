"""Rami rimasti senza prova nei moduli dei rifacimenti."""
import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import handover_documentazione, rilavora_senza_esito

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import comune  # noqa: E402
import rifacimenti_in_testa  # noqa: E402


def avvia(modulo):
    with mock.patch.object(sys, "argv", ["x"]), contextlib.redirect_stdout(io.StringIO()):
        try:
            runpy.run_module(f"tools.{modulo}", run_name="__main__")
        except SystemExit as uscita:
            return uscita.code
    return None


class CoperturaRifacimentiTest(unittest.TestCase):
    def test_manca_stampa_le_frasi(self):
        uscita = io.StringIO()
        with mock.patch.object(handover_documentazione.doc_obbligatoria, "file_cambiati_da",
                               return_value=["modulo.py"]), contextlib.redirect_stdout(uscita):
            self.assertEqual(handover_documentazione.main(["x", "manca", "base", "."]), 0)
        self.assertIn("manca la documentazione", uscita.getvalue())

    def test_avvio_da_riga_di_comando(self):
        self.assertEqual(avvia("handover_documentazione"), 2)
        self.assertEqual(avvia("rilavora_senza_esito"), 2)

    def test_registro_illeggibile(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "fila-x.log").mkdir()
            self.assertEqual(rilavora_senza_esito.ordine_della_sessione(Path(tmp), "s"), "")

    def test_hook_fuori_da_git(self):
        with mock.patch.object(rifacimenti_in_testa.comune, "git", return_value=""):
            self.assertIsNone(rifacimenti_in_testa.da_evento({"tool_input": {"command": "cat fila.txt"}}))

    def test_hook_avviato_come_programma(self):
        with mock.patch.object(comune, "esegui") as esegui:
            runpy.run_path(str(HOOKS / "rifacimenti_in_testa.py"), run_name="__main__")
        esegui.assert_called_once()


if __name__ == "__main__":
    unittest.main()
