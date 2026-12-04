"""Copertura di tools/ramo_base.py: git muto e lettura dell'interruttore."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ramo_base


def _git(codice=0, out=""):
    return mock.Mock(returncode=codice, stdout=out)


class InterruttoreTest(unittest.TestCase):
    def test_file_interruttore_con_git_che_risponde(self):
        with mock.patch.object(ramo_base.subprocess, "run", return_value=_git(0, "/repo/.git\n")):
            self.assertEqual(ramo_base.file_interruttore("/repo"), Path("/repo/runs/ramo-base.txt"))

    def test_file_interruttore_con_git_che_fallisce(self):
        for risposta in (_git(1, "x"), _git(0, "  ")):
            with mock.patch.object(ramo_base.subprocess, "run", return_value=risposta):
                self.assertIsNone(ramo_base.file_interruttore("/repo"))

    def test_da_file_nelle_prove_non_legge(self):
        self.assertEqual(ramo_base._da_file(), "")

    def test_da_file_legge_e_gestisce_gli_errori(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "ramo-base.txt"
            f.write_text(" sviluppo \n", encoding="utf-8")
            with mock.patch.dict(ramo_base.sys.modules), mock.patch.object(ramo_base, "file_interruttore", return_value=f):
                del ramo_base.sys.modules["unittest"]
                self.assertEqual(ramo_base._da_file(), "sviluppo")
                with mock.patch.object(ramo_base, "file_interruttore", return_value=Path(tmp) / "manca"):
                    self.assertEqual(ramo_base._da_file(), "")
                with mock.patch.object(ramo_base, "file_interruttore", return_value=None):
                    self.assertEqual(ramo_base._da_file(), "")


if __name__ == "__main__":
    unittest.main()
