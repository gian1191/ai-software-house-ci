import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tools import load_guard


class LoadGuardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        patch = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": self.dir.name, "LOAD_GUARD_OFF": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.dir.cleanup)
        # Nei test il Mac non conta: solo i posti.
        busy = mock.patch.object(load_guard, "busy_reason", return_value=None)
        busy.start()
        self.addCleanup(busy.stop)

    def test_ricerca_un_posto_solo(self):
        first = load_guard.acquire("ricerca", lower=False)
        self.assertIsNone(load_guard._try_take("ricerca"))
        first.release()
        again = load_guard._try_take("ricerca")
        self.assertIsNotNone(again)
        again.release()

    def test_sviluppo_due_posti(self):
        a, b = load_guard._try_take("sviluppo"), load_guard._try_take("sviluppo")
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertIsNone(load_guard._try_take("sviluppo"))
        a.release(), b.release()

    def test_coda_con_messaggio_in_italiano(self):
        held = load_guard._try_take("suite")
        messages = []
        with mock.patch.object(load_guard, "CHECK_EVERY", 0.01):
            load_guard.acquire("suite", say=messages.append, label="prova", max_wait=0.05, lower=False)
        held.release()
        self.assertTrue(any("In attesa: il Mac è occupato" in m for m in messages), messages)
        self.assertTrue(any("parto lo stesso" in m for m in messages), messages)

    def test_aspetta_se_il_mac_e_carico(self):
        messages = []
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (9.0 su 8)"), \
                mock.patch.object(load_guard, "CHECK_EVERY", 0.01):
            slot = load_guard.acquire("sviluppo", say=messages.append, max_wait=0.05, lower=False)
        slot.release()
        self.assertTrue(any("carico alto" in m for m in messages), messages)

    def test_posto_liberato_se_il_processo_muore(self):
        code = ("from tools import load_guard; import os; load_guard.acquire('ricerca', lower=False); os._exit(0)")
        subprocess.run([sys.executable, "-c", code], check=True, env=os.environ,
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        slot = load_guard._try_take("ricerca")
        self.assertIsNotNone(slot)
        slot.release()

    def test_classe_sconosciuta(self):
        with self.assertRaises(ValueError):
            load_guard.acquire("boh")

    def test_niced_argv(self):
        argv = load_guard.niced_argv(["ffmpeg", "-i", "x"])
        self.assertEqual(argv[-3:], ["ffmpeg", "-i", "x"])
        self.assertIn("nice", argv)
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"}):
            self.assertEqual(load_guard.niced_argv(["ls"]), ["ls"])

    def test_spento(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"}):
            a, b = load_guard.acquire("ricerca"), load_guard.acquire("ricerca")
            a.release(), b.release()


if __name__ == "__main__":
    unittest.main()
