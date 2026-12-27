import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests.senza_chiave_sonar import setUpModule  # noqa: F401
from tools import promozione_giro as pg


class Eseguito:
    def __init__(self, uscita="", codice=0):
        self.stdout, self.returncode = uscita, codice


class TestScritture(unittest.TestCase):
    def test_errori_di_scrittura_si_ignorano(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").write_text("file, non cartella")
            pg._ricorda(Path(d), 5.0)
            pg._scrivi_blocco(Path(d), "x")


class TestSonarDopo(unittest.TestCase):
    def test_commit_di_main_non_trovato(self):
        esegui = mock.Mock(return_value=Eseguito(""))
        with mock.patch.dict(pg.os.environ, {"SONAR_TOKEN": "t"}):
            self.assertIn("commit di main non trovato", pg.sonar_dopo(Path("."), esegui))


class TestPasso(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(pg, "ramo_base", return_value=pg.SVILUPPO),
                  mock.patch.object(pg, "main_ha_lavoro_non_in_sviluppo", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def test_da_promuovere_in_errore_si_comporta_come_se_servisse(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(pg.promuovi, "da_promuovere", side_effect=RuntimeError("git")), \
                mock.patch.object(pg.promozione_pr, "assicura", return_value="PR aperta"):
            self.assertEqual(pg.passo(Path(d), ora=10**9), ["PR aperta"])

    def test_promozione_vera_e_errore(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(pg.promuovi, "da_promuovere", return_value=True), \
                mock.patch.object(pg.promozione_pr, "assicura", return_value=""):
            with mock.patch.object(pg.promuovi, "promuovi", return_value="main uguale") as p:
                self.assertEqual(pg.passo(Path(d), ora=10**9), ["promozione: main uguale"])
                self.assertTrue(p.call_args.kwargs["pubblica"])
                self.assertEqual(p.call_args.kwargs["ci"], pg.promozione_ci.motivo)
                with mock.patch.object(pg.promozione_verifica, "verifica", return_value="") as v:
                    p.call_args.kwargs["verifica"]("albero")
                    v.assert_called_once()
            with mock.patch.object(pg.promuovi, "promuovi", side_effect=RuntimeError("rotto")):
                self.assertEqual(pg.passo(Path(d), ora=10**9 + 1000), ["promozione in main non riuscita: rotto"])

    def test_come_script_non_fa_niente_se_la_promozione_e_spenta(self):
        with mock.patch("tools.ramo_base.ramo_base", return_value="main"), redirect_stdout(io.StringIO()) as out:
            runpy.run_module("tools.promozione_giro", run_name="__main__")
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
