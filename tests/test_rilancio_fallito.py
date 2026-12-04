import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tools import rilancio


class TestRilancioFallito(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        (self.runs / "s1").mkdir()
        self.segno = self.runs / "s1" / rilancio.SEGNO

    def pid_morto(self):
        p = subprocess.Popen(["true"])
        p.wait()
        return p.pid

    def test_processo_morto_non_e_rilanciata_ma_fallita(self):
        self.segno.write_text(str(self.pid_morto()))
        self.assertIsNone(rilancio.rilanciata_il(self.runs, "s1", 0))
        self.assertTrue(rilancio.rilancio_fallito(self.runs, "s1", 0))

    def test_processo_vivo_resta_rilanciata(self):
        self.segno.write_text(str(os.getpid()))
        self.assertIsNotNone(rilancio.rilanciata_il(self.runs, "s1", 0))
        self.assertFalse(rilancio.rilancio_fallito(self.runs, "s1", 0))

    def test_con_eventi_nuovi_non_e_fallito(self):
        self.segno.write_text(str(self.pid_morto()))
        self.assertFalse(rilancio.rilancio_fallito(self.runs, "s1", time.time() + 10))

    def test_lancio_con_errore_non_scrive_il_segno(self):
        (self.runs / "s1" / "events.jsonl").write_text('{"phase": "session_start", "project_path": "%s"}\n' % self.tmp.name)
        esito = rilancio.rilancia(self.runs, "s1", "errore", 0,
                                  lancia=lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", ""))
        self.assertFalse(esito["ok"])
        self.assertFalse(self.segno.exists())

    def test_il_segno_ricorda_il_pid_e_dopo_morte_si_riprova_subito(self):
        (self.runs / "s1" / "events.jsonl").write_text('{"phase": "session_start", "project_path": "%s"}\n' % self.tmp.name)
        morto = self.pid_morto()
        ok = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, f"processo {morto}), log", "")
        self.assertTrue(rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=ok)["ok"])
        self.assertEqual(self.segno.read_text(), str(morto))
        self.assertTrue(rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=ok)["ok"])


if __name__ == "__main__":
    unittest.main()
