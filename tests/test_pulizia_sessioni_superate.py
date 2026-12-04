import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import pulizia_sessioni_superate as p


def _s(nome, status="non approvata", last=1, task="ordine"):
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


def finto(comando, **_):
    if comando[:3] == ["gh", "pr", "list"]:
        return SimpleNamespace(returncode=0, stdout=json.dumps([]))
    return SimpleNamespace(returncode=0, stdout="")


class PuliziaSessioniSuperateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name) / "runs"
        for nome in ("a", "b"):
            (self.runs / nome).mkdir(parents=True)
        self.sommari = [_s("a", task="uno"), _s("b", task="due")]
        self.registro: list[str] = []

    def passo(self, applica, **kw):
        return p.passo(self.runs, "20261121", applica=applica, sommari=self.sommari, in_main=lambda n: n == "a",
                       sostituite=set(), esegui=finto, registra=self.registro.extend, **kw)

    def test_senza_esegui_non_cambia_niente(self):
        righe = self.passo(False)
        self.assertTrue((self.runs / "a").is_dir())
        self.assertIn("Toglierei la sessione a", righe[0])
        self.assertEqual(self.registro, [])

    def test_con_esegui_va_nel_cestino_e_registra(self):
        righe = self.passo(True)
        self.assertFalse((self.runs / "a").exists())
        self.assertTrue((self.runs / "cestino-sessioni" / "20261121" / "a").is_dir())
        self.assertTrue((self.runs / "b").is_dir())
        self.assertIn("Tolgo la sessione a", righe[0])
        self.assertEqual(self.registro, righe)

    def test_da_rifare_non_si_tocca(self):
        (self.runs / "a" / "stato-sessione.json").write_text(json.dumps({"stato": "da rifare", "storico": []}), encoding="utf-8")
        self.passo(True)
        self.assertTrue((self.runs / "a").is_dir())


if __name__ == "__main__":
    unittest.main()
