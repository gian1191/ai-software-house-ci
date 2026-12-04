#!/usr/bin/env python3
"""Test per attese_ravvicinate.py: almeno 10 casi come da specifica."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import attese_ravvicinate  # noqa: E402
import comune  # noqa: E402


class TestAtteseRavvicinate(unittest.TestCase):
    """Test unitari della funzione pura decidi()."""

    def _evento(self, tool_name, tool_input):
        return {
            "hook_event_name": "PreToolUse",
            "cwd": "/tmp",
            "tool_name": tool_name,
            "tool_input": tool_input
        }

    # ScheduleWakeup
    def test_wakeup_300_blocca(self):
        evento = self._evento("ScheduleWakeup", {"delaySeconds": 300})
        self.assertEqual(attese_ravvicinate.da_evento(evento), ("blocca", "I controlli li fa uno script, non Claude. Intervallo minimo 20 minuti."))

    def test_wakeup_1800_passa(self):
        evento = self._evento("ScheduleWakeup", {"delaySeconds": 1800})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_wakeup_1200_passa(self):
        evento = self._evento("ScheduleWakeup", {"delaySeconds": 1200})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    # CronCreate
    def test_cron_ogni_5_minuti_blocca(self):
        evento = self._evento("CronCreate", {"cron": "*/5 * * * *"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_cron_ogni_20_minuti_passa(self):
        evento = self._evento("CronCreate", {"cron": "*/20 * * * *"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_cron_stelle_minuti_blocca(self):
        evento = self._evento("CronCreate", {"cron": "* * * * *"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_cron_orario_fisso_passa(self):
        evento = self._evento("CronCreate", {"cron": "0 9 * * *"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    # Monitor
    def test_monitor_300000_blocca(self):
        evento = self._evento("Monitor", {"timeout_ms": 300000})
        self.assertEqual(attese_ravvicinate.da_evento(evento), ("blocca", "I controlli li fa uno script, non Claude. Intervallo minimo 20 minuti."))

    def test_monitor_1800000_passa(self):
        evento = self._evento("Monitor", {"timeout_ms": 1800000})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_monitor_1200000_passa(self):
        evento = self._evento("Monitor", {"timeout_ms": 1200000})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    # Bash - cicli di attesa
    def test_bash_until_sleep_30_blocca(self):
        evento = self._evento("Bash", {"command": "until false; do sleep 30; done"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_bash_while_sleep_100_blocca(self):
        evento = self._evento("Bash", {"command": "while true; do sleep 100; done"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_bash_ciclo_sleep_1200_passa(self):
        evento = self._evento("Bash", {"command": "while true; do sleep 1200; done"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_bash_ciclo_in_background_passa(self):
        evento = self._evento("Bash", {"command": "while true; do sleep 30; done &"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    # Bash - sleep standalone
    def test_bash_sleep_5_passa(self):
        evento = self._evento("Bash", {"command": "sleep 5"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_bash_sleep_60_passa(self):
        evento = self._evento("Bash", {"command": "sleep 60"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_bash_sleep_120_blocca(self):
        evento = self._evento("Bash", {"command": "sleep 120"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_bash_sleep_300_blocca(self):
        evento = self._evento("Bash", {"command": "sleep 300"})
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_bash_comando_qualsiasi_passa(self):
        evento = self._evento("Bash", {"command": "ls -la && echo hello"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    def test_bash_sleep_in_background_passa(self):
        evento = self._evento("Bash", {"command": "sleep 300 &"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))

    # Strumenti non gestiti
    def test_strumento_sconosciuto_passa(self):
        evento = self._evento("Edit", {"file_path": "a.py"})
        self.assertIsNone(attese_ravvicinate.da_evento(evento))


class TestDaRiga(unittest.TestCase):
    """Test di integrazione: lancia lo script come farebbe Claude Code."""

    def lancia(self, evento):
        r = subprocess.run([sys.executable, str(HOOKS / "attese_ravvicinate.py")],
                           input=json.dumps(evento), capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout, r.stderr

    def test_blocca_wakeup_breve(self):
        codice, _, err = self.lancia({
            "hook_event_name": "PreToolUse", "cwd": "/tmp", "tool_name": "ScheduleWakeup",
            "tool_input": {"delaySeconds": 300}
        })
        self.assertEqual(codice, 2)
        self.assertIn("Intervallo minimo 20 minuti", err)

    def test_via_libera_wakeup_lungo(self):
        codice, out, _ = self.lancia({
            "hook_event_name": "PreToolUse", "cwd": "/tmp", "tool_name": "ScheduleWakeup",
            "tool_input": {"delaySeconds": 1800}
        })
        self.assertEqual((codice, out), (0, ""))

    def test_input_rotto_via_libera(self):
        r = subprocess.run([sys.executable, str(HOOKS / "attese_ravvicinate.py")],
                           input="non json", capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
