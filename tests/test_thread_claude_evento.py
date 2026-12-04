import os
import unittest
from unittest import mock

from tools import visual_office


class TestThreadClaudeEvento(unittest.TestCase):
    def test_l_evento_di_inizio_porta_il_nome(self):
        with mock.patch.dict(os.environ, {"HOUSE_THREAD_CLAUDE": "Pulsante rilancia"}), \
                mock.patch.object(visual_office, "emit") as emit:
            visual_office.begin_session("p", "s1", "compito")
        self.assertEqual(emit.call_args.kwargs["thread_claude"], "Pulsante rilancia")

    def test_l_evento_senza_nome_resta_vuoto(self):
        with mock.patch.dict(os.environ, {}), mock.patch.object(visual_office, "emit") as emit:
            os.environ.pop("HOUSE_THREAD_CLAUDE", None)
            visual_office.begin_session("p", "s1", "compito")
        self.assertIsNone(emit.call_args.kwargs["thread_claude"])

    def test_il_riassunto_della_sessione_ricorda_il_nome(self):
        info = visual_office.new_summary("s1")
        visual_office.Office.summarize_into(info, {"phase": "session_start", "thread_claude": "Pulsante rilancia", "ts": 1.0})
        self.assertEqual(info["thread_claude"], "Pulsante rilancia")


if __name__ == "__main__":
    unittest.main()
