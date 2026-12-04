#!/usr/bin/env python3
"""
Test di verifica sintassi per tools/session_sync.sh.
Verifica che:
1. bash -n tools/session_sync.sh restituisca exit code 0
2. Il file non contenga più la sequenza " [ " usata come test condizionale
   (usando regex che esclude [[]] e identificatori)
"""
import re
import subprocess
import unittest
from pathlib import Path


class TestSessionSyncSyntax(unittest.TestCase):
    def setUp(self):
        self.project_root = Path(__file__).parent.parent
        self.script_path = self.project_root / "tools" / "session_sync.sh"

    def test_bash_syntax_valid(self):
        """bash -n deve restituire exit code 0 (sintassi valida)."""
        result = subprocess.run(
            ["bash", "-n", str(self.script_path)],
            cwd=self.project_root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"bash -n ha fallito con exit code {result.returncode}:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )

    def test_no_single_bracket_conditionals(self):
        """Il file non deve contenere ' [ ' come test condizionale (escluso [[])."""
        text = self.script_path.read_text(encoding="utf-8")
        # Regex: cerca ' [ ' non preceduto da [ o parola, non seguito da [
        # Questo matcha "[ ... ]" ma non "[[ ... ]]" né "var[ ... ]"
        matches = re.findall(r"(?<![\[\w])\[ (?!\[)", text)
        self.assertEqual(
            matches,
            [],
            f"Trovati {len(matches)} test condizionali con singole parentesi quadre: {matches}",
        )


if __name__ == "__main__":
    unittest.main()
