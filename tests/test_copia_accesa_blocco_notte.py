import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_pubblica, sonar_blocco_notte, sonar_gate_main


class TestCopia(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name)
        (self.casa / "runs").mkdir()
        self.blocco = self.casa / "runs" / "sonar-blocco.txt"
        self.blocco.write_text("x", encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        os.environ.pop("CONTROLLI_PUBBLICI", None)

    def lancia(self):
        with mock.patch.object(sonar_gate_main, "leggi_main", return_value=("OK", 0, 0)) as leggi:
            self.assertEqual(sonar_blocco_notte.esegui(self.casa), "togli")
        return leggi.call_args.args

    def test_spenta_legge_il_privato(self):
        self.assertEqual(self.lancia(), ("t",))

    def test_accesa_legge_la_copia(self):
        (self.casa / "runs" / "controlli-pubblici.txt").write_text("1", encoding="utf-8")
        self.assertEqual(self.lancia(), ("t", promozione_pubblica.PROGETTO))

    def test_leggi_main_chiede_il_progetto_dato(self):
        risposta = mock.Mock(json=mock.Mock(return_value={"projectStatus": {"status": "OK"}, "total": 0}))
        with mock.patch.object(sonar_gate_main.requests, "get", return_value=risposta) as get:
            self.assertEqual(sonar_gate_main.leggi_main("t", "altro"), ("OK", 0, 0))
        parametri = [c.kwargs["params"] for c in get.call_args_list]
        self.assertEqual([p.get("projectKey") or p.get("projectKeys") for p in parametri], ["altro"] * 3)


if __name__ == "__main__":
    unittest.main()
