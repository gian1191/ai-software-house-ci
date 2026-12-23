import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import performance


class TestLavori(unittest.TestCase):
    def test_virgolette_sbilanciate_non_rompono(self):
        self.assertEqual(performance._lavori("echo 'abc"), set())
        self.assertEqual(performance._lavori("whisper 'x.mp3"), {"whisper"})


class TestDaEvento(unittest.TestCase):
    def test_senza_comando_niente(self):
        self.assertIsNone(performance.da_evento({"tool_input": {}}))

    def test_load_guard_del_progetto_dice_occupato(self):
        with mock.patch("tools.load_guard.busy_reason", return_value="troppi lavori"):
            esito = performance.da_evento({"tool_input": {"command": "ffmpeg -i a b"}})
        self.assertEqual(esito[0], "blocca")
        self.assertIn("troppi lavori", esito[1])

    def test_processi_e_load_guard_che_si_rompono(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"HOOK_STATO": d}), \
                mock.patch("tools.load_guard.busy_reason", side_effect=RuntimeError("x")), \
                mock.patch.object(performance.subprocess, "run", side_effect=OSError("ps")):
            esito = performance.da_evento({"tool_input": {"command": "python start_house.py"}})
        self.assertEqual(esito[0], "avvisa")
        self.assertIn("non riesco a misurare il carico (RuntimeError)", esito[1])

    def test_processo_casa_gia_attivo_blocca(self):
        ps = mock.Mock(returncode=0, stdout="python start_house.py\nvim x")
        with mock.patch("tools.load_guard.busy_reason", return_value=None), \
                mock.patch.object(performance.comune, "campo", return_value="python start_house.py"), \
                mock.patch.object(performance.subprocess, "run", return_value=ps):
            esito = performance.da_evento({"cwd": "."})
        self.assertEqual(esito[0], "blocca")
        self.assertIn("già una sessione", esito[1])


if __name__ == "__main__":
    unittest.main()
