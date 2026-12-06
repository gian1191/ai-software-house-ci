"""Hook script_pubblicazione: uno script esterno con `land` deve avere verde pubblico, TEST_CMD e notifica."""
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import script_pubblicazione as hook  # noqa: E402

COMPLETO = """#!/bin/bash
python -m tools.verde_pubblico_prova controlla t "$sha" ~/Ai-Software-House || exit 1
TEST_CMD="/p/python -m unittest tests.x" tools/session_sync.sh land t
osascript -e 'display notification "ok"'
"""
P = "/home/x/.house-notify/verde.sh"


class TestScriptPubblicazione(unittest.TestCase):
    def test_completo_passa(self):
        self.assertIsNone(hook.decidi(P, COMPLETO))

    def test_incompleto_blocca_e_dice_cosa_manca(self):
        esito = hook.decidi(P, "tools/session_sync.sh land t\n")
        self.assertEqual(esito[0], "blocca")
        for parte in ("verde_pubblico_prova", "TEST_CMD", "notifica"):
            self.assertIn(parte, esito[1])

    def test_senza_land_o_fuori_cartella_passa(self):
        self.assertIsNone(hook.decidi(P, "osascript -e 'x'\n"))
        self.assertIsNone(hook.decidi("/home/u/altro/s.sh", "tools/session_sync.sh land t\n"))

    def test_da_evento_write_e_bash(self):
        w = {"tool_name": "Write", "tool_input": {"file_path": P, "content": "tools/session_sync.sh land t"}}
        self.assertEqual(hook.da_evento(w)[0], "blocca")
        b = {"tool_name": "Bash", "tool_input": {"command": "cat > ~/.house-notify/v.sh <<'E'\ntools/session_sync.sh land t\nE"}}
        self.assertEqual(hook.da_evento(b)[0], "blocca")
        self.assertIsNone(hook.da_evento({"tool_name": "Write", "tool_input": {"file_path": P, "content": COMPLETO}}))


if __name__ == "__main__":
    unittest.main()
