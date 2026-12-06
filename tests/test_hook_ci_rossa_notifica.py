import io
import json
import os
import runpy
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import ci_rossa_notifica as hook


class CiRossaNotifica(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cartella = Path(self.dir.name)
        self._vecchia = hook.CARTELLA
        hook.CARTELLA = self.cartella

    def tearDown(self):
        hook.CARTELLA = self._vecchia
        self.dir.cleanup()

    def test_altro_testo_non_fa_nulla(self):
        (self.cartella / "a.txt").write_text("esito\n", encoding="utf-8")
        self.assertIsNone(hook.da_evento({"prompt": "ciao"}))
        self.assertIsNone(hook.da_evento({}))

    def test_ci_rossa_legge_esito_e_log(self):
        (self.cartella / "verde.txt").write_text("land NON riuscito: errore X\n", encoding="utf-8")
        (self.cartella / "verde.log").write_text("riga di log\n", encoding="utf-8")
        azione, testo = hook.da_evento({"prompt": "CI Rossa"})
        self.assertEqual(azione, "contesto")
        self.assertIn("errore X", testo)
        self.assertIn("riga di log", testo)

    def test_esiti_vecchi_ignorati(self):
        f = self.cartella / "vecchio.txt"
        f.write_text("vecchio\n", encoding="utf-8")
        antico = time.time() - 48 * 3600
        os.utime(f, (antico, antico))
        self.assertIn("nessuna notifica recente", hook.da_evento({"prompt": "ci rossa"})[1])

    def test_file_mancante_e_vuoto(self):
        self.assertEqual(hook._coda(self.cartella / "non-c-e.txt", 5), "")
        (self.cartella / "vuoto.txt").write_text("", encoding="utf-8")
        self.assertEqual(hook.esiti(), "")

    def test_errore_di_lettura_cartella(self):
        with mock.patch.object(Path, "glob", side_effect=OSError("no")):
            self.assertEqual(hook.esiti(), "")


class ComeScript(unittest.TestCase):
    def _lancia(self, testo):
        with mock.patch("sys.stdin", io.StringIO(testo)), mock.patch("sys.stdout", io.StringIO()) as out:
            try:
                runpy.run_path(str(Path(hook.__file__)), run_name="__main__")
            except SystemExit:
                pass
        return out.getvalue()

    def test_ci_rossa_stampa_il_contesto(self):
        risposta = json.loads(self._lancia(json.dumps({"prompt": "CI rossa"})))
        self.assertEqual(risposta["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("CI rossa", risposta["hookSpecificOutput"]["additionalContext"])

    def test_altro_o_input_rotto_non_stampa(self):
        self.assertEqual(self._lancia(json.dumps({"prompt": "ciao"})), "")
        self.assertEqual(self._lancia("non è json"), "")
        self.assertEqual(self._lancia("[1]"), "")


if __name__ == "__main__":
    unittest.main()
