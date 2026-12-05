import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copia_accesa, promozione_pubblica, sonar_copertura


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name)
        self.worktree = self.casa / "work" / "tema"
        self.worktree.mkdir(parents=True)
        (self.casa / "runs").mkdir()
        ambiente = mock.patch.dict(os.environ)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        os.environ.pop("CONTROLLI_PUBBLICI", None)

    def accendi(self):
        (self.casa / "runs" / "controlli-pubblici.txt").write_text("1", encoding="utf-8")


class TestAccesa(Base):
    def test_vale_dalla_casa_e_dal_worktree(self):
        self.assertFalse(copia_accesa.accesa(self.worktree))
        self.accendi()
        self.assertTrue(copia_accesa.accesa(self.worktree))
        self.assertTrue(copia_accesa.accesa(self.casa))


class TestLand(Base):
    def progetti_letti(self):
        letti = []

        def copertura(_token, **_ramo):
            letti.append(sonar_copertura.PROGETTO)
            return 100.0

        with mock.patch.object(sonar_copertura, "copertura", side_effect=copertura), \
                mock.patch.object(sonar_copertura, "_motivo_del_land", return_value=None):
            self.assertIsNone(sonar_copertura.motivo_land(self.worktree, "origin/sviluppo", token="t"))
        return letti

    def test_con_interruttore_legge_la_copia_e_poi_torna_com_era(self):
        privato = sonar_copertura.PROGETTO
        self.assertEqual(self.progetti_letti(), [privato])
        self.accendi()
        self.assertEqual(self.progetti_letti(), [promozione_pubblica.PROGETTO])
        self.assertEqual(sonar_copertura.PROGETTO, privato)


if __name__ == "__main__":
    unittest.main()
