"""Lanciato come hook, il blocco del tetto passa la sua decisione al lettore comune degli eventi."""
import runpy
import sys
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).resolve().parents[1] / "tools" / "hooks"
sys.path.insert(0, str(HOOK))
import comune  # noqa: E402


class AvvioTest(unittest.TestCase):
    def test_lanciato_come_hook_usa_da_evento(self):
        with mock.patch.object(comune, "esegui") as esegui:
            moduli = runpy.run_path(str(HOOK / "tetto_pr_aperte.py"), run_name="__main__")
        esegui.assert_called_once_with(moduli["da_evento"])


if __name__ == "__main__":
    unittest.main()
