import io
import os
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import ci_attesa, ci_verde, land_titoli_commit, pentest, ramo_in_main, revisioni_web, sonar_pr, stato_ripiego


class TestTitoliCommit(unittest.TestCase):
    def test_git_che_si_rompe_da_elenco_vuoto(self):
        with mock.patch.object(land_titoli_commit.subprocess, "run", side_effect=OSError("git")):
            self.assertEqual(land_titoli_commit.titoli_dei_commit("origin/main"), [])


class TestCiAttesa(unittest.TestCase):
    def test_come_script_rosso_esce_1(self):
        with mock.patch.object(sys, "argv", ["x", "abc"]), mock.patch.object(ci_verde, "stato_ci", return_value=ci_verde.ROSSO), \
                redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as c:
            runpy.run_module("tools.ci_attesa", run_name="__main__")
        self.assertEqual(c.exception.code, 1)
        self.assertIn("controlli GitHub", out.getvalue())


class TestSonarPr(unittest.TestCase):
    def test_senza_numero_dice_come_si_usa(self):
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"}), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(sonar_pr.main([]), 1)
        self.assertIn("Uso:", out.getvalue())

    def test_come_script_senza_token(self):
        with mock.patch.object(sys, "argv", ["x"]), mock.patch("dotenv.load_dotenv"), \
                mock.patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as c:
            runpy.run_module("tools.sonar_pr", run_name="__main__")
        self.assertEqual(c.exception.code, 1)


class TestRamoInMain(unittest.TestCase):
    def prova(self, risposte):
        with mock.patch.object(ramo_in_main, "_git", side_effect=risposte):
            return ramo_in_main.contenuto_in_main(".", "r", "main")

    def test_merge_base_fallito(self):
        self.assertFalse(self.prova([(1, "")]))

    def test_diff_fallito(self):
        self.assertFalse(self.prova([(0, "abc"), (1, "")]))

    def test_file_assente_in_entrambi_si_salta_e_in_uno_e_diverso(self):
        self.assertTrue(self.prova([(0, "abc"), (0, "a.py"), (1, ""), (1, "")]))
        self.assertFalse(self.prova([(0, "abc"), (0, "a.py"), (0, "h"), (1, "")]))
        self.assertFalse(self.prova([(0, "abc"), (0, "a.py"), (0, "h1"), (0, "h2")]))


class TestPentest(unittest.TestCase):
    def test_parentesi_rotta_poi_json_buono(self):
        r = pentest.parse('{rotto} poi {"falle": [{"gravita": "ALTO"}], "provato": ["x"]}')
        self.assertEqual(len(r["falle"]), 1)


class TestStatoRipiego(unittest.TestCase):
    def test_connessione_usa_psycopg(self):
        finto = mock.Mock()
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgres://x"}), \
                mock.patch.dict(sys.modules, {"psycopg": finto}):
            self.assertIs(stato_ripiego._connessione(), finto.connect.return_value)

    def test_file_non_scrivibile_non_ferma(self):
        with mock.patch.object(Path, "mkdir", side_effect=OSError("no")), \
                mock.patch.dict(os.environ, {}, clear=True):
            stato_ripiego.salva("k", 1, Path("/x/y.json"))


class TestRevisioniWeb(unittest.TestCase):
    def test_git_si_rompe(self):
        with mock.patch.object(revisioni_web.subprocess, "run", side_effect=OSError("git")):
            self.assertEqual(revisioni_web._git(".", "log"), "")

    def test_lavori_in_attesa_salta_nomi_strani_e_senza_commit(self):
        elenco = "main\nai/-brutto\nai/vuoto\nai/ok\nai/fatto"
        def finto(root, *a):
            if a[0] == "for-each-ref":
                return elenco
            if a[0] == "rev-list":
                return "0" if a[2].endswith("vuoto") else "2"
            return "x"
        with mock.patch.object(revisioni_web, "_git", side_effect=finto), \
                mock.patch.object(revisioni_web, "_file_ok", side_effect=lambda r, t: mock.Mock(exists=lambda: t == "fatto")):
            self.assertEqual([x["tema"] for x in revisioni_web.lavori_in_attesa(".")], ["ok"])


if __name__ == "__main__":
    unittest.main()
