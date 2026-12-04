import contextlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import requests

from tools import copertura_non_peggiora as c


def gh(comando):
    return SimpleNamespace(returncode=0, stdout="9\n")


def sonar(quante):
    dati = {"components": [{"path": "modulo", "measures": [{"periods": [{"value": str(quante)}]}]}]}
    risposta = SimpleNamespace(raise_for_status=lambda: None, json=lambda: dati)
    return lambda *a, **k: risposta


class CoperturaNonPeggioraTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name).resolve()
        for contesto in (contextlib.chdir(self.radice), mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"})):
            contesto.__enter__()
            self.addCleanup(contesto.__exit__, None, None, None)
        self.cartella = c.cartella_ordini(self.radice / "runs")
        self.cartella.mkdir(parents=True)
        self.fila = self.cartella / "fila.txt"
        self.fila.write_text("rilavora-pr-1.txt\naltro.txt\n", encoding="utf-8")

    def soglia(self):
        return c.leggi_soglia(self.cartella / "copertura-soglia.txt")

    def test_peggiora_una_volta_poi_soglia_che_scende(self):
        self.assertEqual(len(c.passo(self.radice, gh, sonar(5))), 1)
        righe = self.fila.read_text(encoding="utf-8").splitlines()
        self.assertTrue(righe[1].startswith(c.PREFISSO))
        self.assertIn("- modulo: 5 righe", (self.cartella / righe[1]).read_text(encoding="utf-8"))
        self.assertEqual(c.passo(self.radice, gh, sonar(5)), [])
        self.assertEqual(c.passo(self.radice, gh, sonar(2)), [])
        self.assertEqual(self.soglia(), 2)
        self.assertEqual(len(c.passo(self.radice, gh, sonar(3))), 1)

    def test_sonar_o_gh_muti_non_cambiano_niente(self):
        def guasto(*a, **k):
            raise requests.ConnectionError("rete")
        senza = SimpleNamespace(returncode=1, stdout="")
        self.assertEqual(c.passo(self.radice, gh, guasto), [])
        self.assertEqual(c.passo(self.radice, lambda comando: senza, sonar(5)), [])
        self.assertEqual(self.soglia(), 0)
        self.fila.unlink()
        self.assertEqual(c.passo(self.radice, gh, sonar(5)), [])

    def test_senza_misure_e_fuori_cartella(self):
        self.assertEqual(c._numero({}), 0)
        with tempfile.TemporaryDirectory() as fuori:
            self.assertEqual(c.passo(Path(fuori), gh, sonar(5)), [])


if __name__ == "__main__":
    unittest.main()
