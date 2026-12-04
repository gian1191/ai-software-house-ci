import os
import sys
import tempfile
import unittest

sys.path.insert(0, "tools/hooks")
import pulizia_automatica as hook


class TestHookPuliziaAutomatica(unittest.TestCase):
    def test_decidi_vuota(self):
        self.assertIsNone(hook.decidi([]))

    def test_decidi_riga(self):
        self.assertEqual(hook.decidi(["tolgo il ramo x."]),
                         ("avvisa", "Pulizia automatica: tolgo il ramo x."))

    def test_da_evento_non_stop(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["HOOK_STATO"] = d
            evento = {"hook_event_name": "PreToolUse", "cwd": d}
            self.assertIsNone(hook.da_evento(evento))

    def test_da_evento_stop_hook_active(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["HOOK_STATO"] = d
            evento = {"hook_event_name": "Stop", "stop_hook_active": True, "cwd": d}
            self.assertIsNone(hook.da_evento(evento))


if __name__ == "__main__":
    unittest.main()
