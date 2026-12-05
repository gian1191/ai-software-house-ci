import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copertura_non_peggiora as cnp
from tools import promozione_pubblica, sonar_copertura


class TestCopia(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name).resolve()
        self.ordini = self.casa / "runs" / "cotti-ordini"
        self.ordini.mkdir(parents=True)
        (self.casa / "runs" / "controlli-pubblici.txt").write_text("1", encoding="utf-8")
        self.fila = self.ordini / "fila.txt"
        self.fila.write_text("uno.txt\n", encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        os.environ.pop("CONTROLLI_PUBBLICI", None)
        self.progetti = []

    def chiedi(self, _url, params, **_altro):
        self.progetti.append((params["component"], params["pullRequest"]))
        dati = {"components": [{"path": "tools/a.py", "measures": [{"periods": [{"value": "3"}]}]}]}
        return mock.Mock(json=mock.Mock(return_value=dati))

    def mai_gh(self, _comando):
        raise AssertionError("con la copia accesa il repo privato non si interroga")

    def passo(self, **pr):
        with mock.patch.object(sonar_copertura, "pr_sviluppo", **pr):
            return cnp.passo(self.casa, self.mai_gh, self.chiedi)

    def test_legge_la_richiesta_della_copia(self):
        righe = self.passo(return_value=("4", "abc"))
        self.assertEqual(self.progetti, [(promozione_pubblica.PROGETTO, 4)])
        self.assertIn("0 -> 3", righe[0])

    def test_senza_richiesta_o_sonar_muto_non_fa_niente(self):
        self.assertEqual(self.passo(return_value=None), [])
        self.assertEqual(self.passo(side_effect=sonar_copertura.CoperturaNonLetta("no")), [])

    def test_non_raddoppia_l_ordine_automatico(self):
        self.fila.write_text("rilavora-copertura-sviluppo-1.txt\n", encoding="utf-8")
        self.assertEqual(self.passo(return_value=("4", "abc")), [])
        self.assertEqual(self.progetti, [])


if __name__ == "__main__":
    unittest.main()
