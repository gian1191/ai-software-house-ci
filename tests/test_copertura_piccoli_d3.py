import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

from tools import limite_claude, promozione_pr, ramo_superato, sonar_dopo_land, tetto_runs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import usa_la_casa


class TestLimiteClaude(unittest.TestCase):
    def test_mezzanotte_e_ora_impossibile(self):
        adesso = datetime(2026, 12, 1, 10, 0)
        self.assertEqual(limite_claude.fine_limite("resets 12am", adesso).hour, 0)
        self.assertEqual(limite_claude.fine_limite("resets at 25:00", adesso), adesso + limite_claude.ATTESA_BASE)

    def test_pausa_con_fuso_orario_si_confronta(self):
        with tempfile.TemporaryDirectory() as d:
            fine = "2099-01-01T10:00:00+00:00"
            (Path(d) / limite_claude.NOME_FILE).write_text(json.dumps({"fino_a": fine}))
            attiva, quando = limite_claude.pausa_attiva(Path(d), datetime(2026, 1, 1))
        self.assertTrue(attiva)
        self.assertIsNone(quando.tzinfo)


class TestPromozionePr(unittest.TestCase):
    def test_gh_fallisce_e_json_rotto(self):
        self.assertIsNone(promozione_pr.chiudi_inutili(Path("."), lambda *a, **k: R(returncode=1, stdout="")))
        self.assertIsNone(promozione_pr.chiudi_inutili(Path("."), lambda *a, **k: R(returncode=0, stdout="{rotto")))


class TestRamoSuperato(unittest.TestCase):
    def prova(self, risposte):
        it = iter(risposte)
        with mock.patch.object(ramo_superato, "riferimento", return_value="origin/main"):
            return ramo_superato.ramo_superato("r", Path("."), lambda *a, **k: next(it))

    def test_nessun_file_main_non_lo_ha_toccato_e_file_assente_nel_ramo(self):
        ok = R(returncode=0, stdout="abc\n")
        self.assertIsNone(self.prova([ok, R(returncode=0, stdout="")]))
        self.assertIsNone(self.prova([ok, R(returncode=0, stdout="a.py\n"), ok, R(returncode=0, stdout="")]))
        self.assertIsNone(self.prova([ok, R(returncode=0, stdout="a.py\n"), ok, ok, R(returncode=1, stdout="")]))


class TestSonarDopoLand(unittest.TestCase):
    def test_senza_token(self):
        commit = "a" * 40
        with mock.patch.object(sonar_dopo_land, "load_dotenv"), mock.patch.dict(os.environ, {}, clear=True), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(sonar_dopo_land.main([commit]), 1)
        self.assertIn("SONAR_TOKEN mancante", out.getvalue())


class TestTettoRuns(unittest.TestCase):
    def test_peso_di_link_e_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "f.txt"
            f.write_text("abc")
            l = Path(d) / "l"
            l.symlink_to(f)
            self.assertEqual(tetto_runs.peso(l), 0)
            self.assertEqual(tetto_runs.peso(f), 3)


class TestUsaLaCasa(unittest.TestCase):
    def test_file_dichiarati_illeggibile(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".claude"))
            with open(os.path.join(d, ".claude", "collegamento-minimo.txt"), "wb") as f:
                f.write(b"\xff\xfe\xfa")
            self.assertEqual(usa_la_casa._leggi_dichiarati(d), [])


if __name__ == "__main__":
    unittest.main()
