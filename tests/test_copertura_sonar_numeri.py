import io
import os
import runpy
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

from tools import sonar_conteggio as sc
from tools import sonar_duplicazione as sd


def risposta(corpo):
    r = mock.Mock()
    r.json.return_value = corpo
    return r


def esegui(modulo, argv=()):
    out = io.StringIO()
    with redirect_stdout(out):
        codice = modulo.main(list(argv))
    return codice, out.getvalue()


def setUpModule():
    # il progetto privato: l'interruttore vero del Mac non deve cambiare l'esito
    spento = unittest.mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})
    spento.start()
    unittest.addModuleCleanup(spento.stop)


class Base(unittest.TestCase):
    modulo = sc

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "buono.txt"
        for p in (mock.patch.object(self.modulo, "FILE_BUONO", self.file),
                  mock.patch.object(self.modulo, "load_dotenv"),
                  mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"})):
            p.start()
            self.addCleanup(p.stop)


class TestConteggio(Base):
    def con(self, totale):
        return mock.patch.object(sc.requests, "get", return_value=risposta({"paging": {"total": totale}}))

    def test_conta_aperte_legge_il_totale(self):
        with self.con(7) as get:
            self.assertEqual(sc.conta_aperte(), 7)
        self.assertEqual(get.call_args.kwargs["params"]["branch"], "main")

    def test_numero_buono_assente_e_presente(self):
        self.assertIsNone(sc.numero_buono())
        self.file.write_text("4\n")
        self.assertEqual(sc.numero_buono(), 4)

    def test_salva_ricorda_il_numero(self):
        with self.con(5):
            self.assertEqual(esegui(sc, ["salva"])[0], 0)
        self.assertEqual(self.file.read_text(), "5\n")

    def test_primo_controllo_ricorda(self):
        with self.con(5):
            codice, testo = esegui(sc)
        self.assertEqual(codice, 0)
        self.assertIn("Nessun numero buono", testo)

    def test_peggiorato_migliorato_e_uguale(self):
        self.file.write_text("5\n")
        with self.con(6):
            self.assertEqual(esegui(sc)[0], 1)
        with self.con(3):
            self.assertEqual(esegui(sc)[0], 0)
        self.assertEqual(self.file.read_text(), "3\n")
        with self.con(3):
            self.assertIn("non peggiorato", esegui(sc)[1])


class TestDuplicazione(Base):
    modulo = sd

    def con(self, misure):
        return mock.patch.object(sd.requests, "get", return_value=risposta({"component": {"measures": misure}}))

    def test_leggi_percentuale(self):
        with self.con([{"value": "3.5"}]):
            self.assertEqual(sd.leggi_percentuale(), 3.5)
        with self.con([]):
            self.assertEqual(sd.leggi_percentuale(), 0.0)

    def test_valore_buono(self):
        self.assertIsNone(sd.valore_buono())
        self.file.write_text("2.5\n")
        self.assertEqual(sd.valore_buono(), 2.5)

    def test_errore_di_lettura(self):
        with mock.patch.object(sd.requests, "get", side_effect=requests.ConnectionError("x")):
            self.assertEqual(esegui(sd)[0], 1)

    def test_primo_peggiorato_migliorato(self):
        with self.con([{"value": "2"}]):
            self.assertIn("Nessuna percentuale", esegui(sd)[1])
            self.file.write_text("1.0\n")
            self.assertEqual(esegui(sd)[0], 1)
            self.file.write_text("3.0\n")
            self.assertEqual(esegui(sd)[0], 0)
        self.assertEqual(self.file.read_text(), "2.0\n")

    def test_come_script(self):
        with mock.patch("requests.get", side_effect=requests.ConnectionError("x")), \
                mock.patch("dotenv.load_dotenv"), mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"}), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as c:
            runpy.run_module("tools.sonar_duplicazione", run_name="__main__")
        self.assertEqual(c.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
