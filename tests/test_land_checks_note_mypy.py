"""Le righe «note:» di mypy non devono bloccare lo sbarramento di qualità."""
import subprocess
import unittest
from unittest import mock

from tools import land_checks


class NoteMypyTest(unittest.TestCase):
    def test_is_note(self):
        self.assertTrue(land_checks.is_note("note: By default the bodies of untyped functions are not checked"))
        self.assertFalse(land_checks.is_note('error: Need type annotation for "x"  [var-annotated]'))

    def test_note_ignorata_ed_errore_no(self):
        added = {"tools/x.py": {29: "def f(): pass", 30: "y = {}"}}
        out = (
            "tools/x.py:29: note: By default the bodies of untyped functions are not checked  [annotation-unchecked]\n"
            'tools/x.py:30: error: Need type annotation for "y"  [var-annotated]\n'
        )
        fake = subprocess.CompletedProcess([], 1, stdout=out, stderr="")
        with mock.patch("subprocess.run", return_value=fake), mock.patch("pathlib.Path.exists", return_value=True):
            found = land_checks.tool_findings(["tools/x.py"], added)
        self.assertEqual({n for _, n, _ in found}, {30})


if __name__ == "__main__":
    unittest.main()
