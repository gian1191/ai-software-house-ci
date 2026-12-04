"""I due bivi rimasti senza prova nei moduli dei rifacimenti: niente da scrivere, niente da dire."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import handover_documentazione as h
from tools import percorso_sicuro
from tools import rilavora_senza_esito as r


class BiviTest(unittest.TestCase):
    def test_passaggio_di_consegne_non_necessario_non_stampa(self):
        uscita = io.StringIO()
        with mock.patch.object(h.percorso_sicuro, "dentro", return_value=Path("o.txt")), \
                mock.patch.object(h.doc_obbligatoria, "file_cambiati_da", return_value=[]), \
                mock.patch.object(h, "aggiungi", return_value=False), contextlib.redirect_stdout(uscita):
            self.assertEqual(h.main(["x", "scrivi", "3", "base", "cartella", "o.txt"]), 0)
        self.assertEqual(uscita.getvalue(), "")

    def test_nessun_rifacimento_nessuna_frase(self):
        uscita = io.StringIO()
        with tempfile.TemporaryDirectory() as cartella:
            stato = Path(cartella) / "stato.txt"
            stato.write_text("", encoding="utf-8")
            argomenti = ["x", cartella, str(stato), "7", "ai-house/Ai-Software-House-20261202-000000"]
            with mock.patch.object(percorso_sicuro, "dentro", side_effect=Path), \
                    mock.patch.object(r, "rilavora", return_value=""), contextlib.redirect_stdout(uscita):
                self.assertEqual(r.main(argomenti), 0)
        self.assertEqual(uscita.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
