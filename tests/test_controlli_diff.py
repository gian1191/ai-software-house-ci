import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import controlli_diff, sonar_copertura


class TestControlliDiff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.albero = Path(tmp.name)

    def casa(self):
        (self.albero / "tools").mkdir()
        for nome in ("session_sync.sh", "controlli_diff.py"):
            (self.albero / "tools" / nome).write_text("", encoding="utf-8")

    def test_altri_progetti_non_hanno_il_comando(self):
        self.assertIsNone(controlli_diff.comando(self.albero, "abc123"))
        self.assertIsNone(controlli_diff.motivo(self.albero, "abc123", mock.Mock(side_effect=AssertionError), 5))

    def test_nella_casa_non_si_rimette_in_coda_da_solo(self):
        self.casa()
        self.assertTrue(controlli_diff.comando(self.albero, "abc123", "py").startswith("LOAD_GUARD_OFF=1 py -m"))

    def test_motivo(self):
        self.casa()
        self.assertIsNone(controlli_diff.motivo(self.albero, "abc", lambda *a: {"passed": True}, 5))
        testo = controlli_diff.motivo(self.albero, "abc", lambda *a: {"passed": False, "output": "riga 28"}, 5)
        self.assertIn("riga 28", testo)

    def esegui(self, argomenti, codici):
        giri = iter(codici)
        with contextlib.redirect_stdout(io.StringIO()):
            return controlli_diff.main(argomenti, lambda *a, **k: mock.Mock(returncode=next(giri)))

    def test_main(self):
        quanti = len(controlli_diff.PASSI)
        self.assertEqual(self.esegui(["abc123"], [0] * quanti), 0)
        self.assertEqual(self.esegui(["abc123"], [0, 1]), 1)
        self.assertEqual(self.esegui([], []), 2)


class TestRigheSenzaSonar(unittest.TestCase):
    def test_file_senza_prove_e_righe_scoperte(self):
        with mock.patch.object(sonar_copertura, "senza_test", return_value=["tools/x.py"]):
            self.assertIn("tools/x.py", sonar_copertura.motivo_diff(Path("."), "abc"))
        with mock.patch.object(sonar_copertura, "senza_test", return_value=[]), \
                mock.patch.object(sonar_copertura, "motivo_righe_nuove", return_value="scoperte"):
            self.assertEqual(sonar_copertura.motivo_diff(Path("."), "abc"), "scoperte")

    def test_modo_righe(self):
        for motivo, atteso in ((None, 0), ("scoperte", 1)):
            with mock.patch.object(sonar_copertura, "motivo_diff", return_value=motivo), \
                    mock.patch.object(sonar_copertura, "come_la_pubblicazione", return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sonar_copertura.main(["righe", "abc"]), atteso)

    def test_modo_righe_prova_anche_come_la_pubblicazione(self):
        # G25: un comando solo per le sessioni; la prova della pubblicazione parte dopo le righe, con la stessa base
        rossa = "prove rosse: test_x (tests.test_y.Y.test_x); fallirebbe quando la casa pubblica"
        with mock.patch.object(sonar_copertura, "motivo_diff", return_value=None), \
                mock.patch.object(sonar_copertura.promozione_verifica, "come_la_pubblicazione",
                                  return_value=rossa) as prova, \
                contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sonar_copertura.main(["righe", "abc"]), 1)
        prova.assert_called_once_with(Path.cwd(), main="abc")
        self.assertIn("fallirebbe quando la casa pubblica", uscita.getvalue())
        with mock.patch.object(sonar_copertura, "motivo_diff", return_value="scoperte"), \
                mock.patch.object(sonar_copertura.promozione_verifica, "come_la_pubblicazione") as prova, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sonar_copertura.main(["righe", "abc"]), 1)
        prova.assert_not_called()  # già fermo per le righe: niente seconda attesa


if __name__ == "__main__":
    unittest.main()
