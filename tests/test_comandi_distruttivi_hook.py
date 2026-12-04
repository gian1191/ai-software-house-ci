import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import comandi_distruttivi_hook


class ComandiDistruttiviHookTest(unittest.TestCase):
    def test_reset_duro_bloccato(self):
        evento = {"tool_input": {"command": "git reset --hard"}}
        self.assertEqual(comandi_distruttivi_hook.da_evento(evento)[0], "blocca")

    def test_kill_chiede(self):
        evento = {"tool_input": {"command": "kill 1234"}}
        self.assertEqual(comandi_distruttivi_hook.da_evento(evento)[0], "chiedi")

    def test_comando_normale_passa(self):
        self.assertIsNone(comandi_distruttivi_hook.da_evento({"tool_input": {"command": "ls"}}))

    def test_evento_vuoto_passa(self):
        self.assertIsNone(comandi_distruttivi_hook.da_evento({}))


if __name__ == "__main__":
    unittest.main()
