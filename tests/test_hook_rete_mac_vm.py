"""Hook rete_mac_vm: blocca sui comandi di rete GitHub lanciati nella shell del Mac, tace sul resto."""
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import rete_mac_vm as hook  # noqa: E402


def _ev(comando, nome="mcp__remote-devices__device_bash"):
    return {"hook_event_name": "PreToolUse", "cwd": "/tmp", "tool_name": nome, "tool_input": {"command": comando}}


class TestReteMacVm(unittest.TestCase):
    def test_avvisa_sui_comandi_di_rete(self):
        for comando in ("git fetch origin", "cd x && git push -u origin a", "gh api repos/a/b",
                        "tools/session_sync.sh land tema", ".venv/bin/python -m tools.controlli_pubblici pr a b"):
            with self.subTest(comando=comando):
                self.assertEqual(hook.da_evento(_ev(comando))[0], "blocca")

    def test_tace_su_letture_e_altri_strumenti(self):
        self.assertIsNone(hook.da_evento(_ev("ls runs | head; cat file.md; git status; git log --oneline")))
        self.assertIsNone(hook.da_evento(_ev("git push origin a", nome="Bash")))


if __name__ == "__main__":
    unittest.main()
