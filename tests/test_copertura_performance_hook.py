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
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "tools"))
            with open(os.path.join(d, "tools", "load_guard.py"), "w") as f:
                f.write("def busy_reason():\n    return 'troppi lavori'\n")
            with mock.patch.object(performance.comune, "git", return_value=d), \
                    mock.patch.object(performance.comune, "campo", return_value="ffmpeg -i a b"):
                esito = performance.da_evento({"cwd": d})
        self.assertEqual(esito[0], "blocca")
        self.assertIn("troppi lavori", esito[1])

    def test_processi_e_load_guard_che_si_rompono(self):
        with mock.patch.object(performance.comune, "git", side_effect=RuntimeError("x")), \
                mock.patch.object(performance.comune, "campo", return_value="python start_house.py"), \
                mock.patch.object(performance.subprocess, "run", side_effect=OSError("ps")):
            self.assertIsNone(performance.da_evento({}))

    def test_processo_casa_gia_attivo_blocca(self):
        ps = mock.Mock(returncode=0, stdout="python start_house.py\nvim x")
        with mock.patch.object(performance.comune, "git", return_value=""), \
                mock.patch.object(performance.comune, "campo", return_value="python start_house.py"), \
                mock.patch.object(performance.subprocess, "run", return_value=ps):
            esito = performance.da_evento({"cwd": "."})
        self.assertEqual(esito[0], "blocca")
        self.assertIn("già una sessione", esito[1])


if __name__ == "__main__":
    unittest.main()
