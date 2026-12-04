"""Test per tools/pr_solo_vuoti.py e per il suo aggancio nel Revisore."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pr_solo_vuoti
from tools.revisore_revisiona import revisiona


def _git(radice, *args):
    subprocess.run(["git", "-C", radice, *args], check=True, capture_output=True)


class SoloVuotiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.r = self.tmp.name
        _git(self.r, "init", "-q")
        _git(self.r, "config", "user.email", "t@t.t")
        _git(self.r, "config", "user.name", "T")
        (Path(self.r) / "vecchio.txt").write_text("ciao\n")
        _git(self.r, "add", "-A")
        _git(self.r, "commit", "-qm", "base")
        _git(self.r, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(self.r, "checkout", "-qb", "ai/prova")

    def _commit(self, **file):
        for nome, testo in file.items():
            (Path(self.r) / nome).write_text(testo)
        _git(self.r, "add", "-A")
        _git(self.r, "commit", "-qm", "x")

    def test_un_file_vuoto(self):
        self._commit(vuoto="")
        self.assertTrue(pr_solo_vuoti.solo_file_vuoti(self.r, "prova"))

    def test_file_di_soli_spazi(self):
        self._commit(vuoto=" \n\t\n")
        self.assertTrue(pr_solo_vuoti.solo_file_vuoti(self.r, "prova"))

    def test_un_file_pieno_tra_i_vuoti(self):
        self._commit(vuoto="", pieno="codice\n")
        self.assertFalse(pr_solo_vuoti.solo_file_vuoti(self.r, "prova"))

    def test_nessuna_differenza(self):
        self.assertFalse(pr_solo_vuoti.solo_file_vuoti(self.r, "prova"))

    def test_solo_cancellazione_non_e_solo_vuoti(self):
        (Path(self.r) / "vecchio.txt").unlink()
        _git(self.r, "add", "-A")
        _git(self.r, "commit", "-qm", "del")
        self.assertFalse(pr_solo_vuoti.solo_file_vuoti(self.r, "prova"))

    def test_revisore_non_approva_e_non_chiama_il_modello(self):
        self._commit(vuoto="")
        chiama = mock.Mock()
        approvato, feedback = revisiona(self.r, "prova", "r", chiama=chiama, raccogli=mock.Mock())
        self.assertFalse(approvato)
        self.assertEqual(feedback, pr_solo_vuoti.FEEDBACK)
        chiama.assert_not_called()


if __name__ == "__main__":
    unittest.main()
