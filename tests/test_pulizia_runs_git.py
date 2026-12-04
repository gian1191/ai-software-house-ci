"""Prove di pulizia_runs su un vero repository git temporaneo."""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_runs as pr


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


class RunsGitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "a.txt").write_text("a")
        git(self.root, "add", "a.txt")
        git(self.root, "commit", "-q", "-m", "uno")

    def cartella(self, nome, ore_fa):
        path = self.root / "runs" / nome
        path.mkdir(parents=True)
        antico = time.time() - ore_fa * 3600
        os.utime(path, (antico, antico))
        return path

    def test_radice_git_e_errore_fuori_da_un_repo(self):
        self.assertEqual(pr._get_git_root(self.root), self.root)
        with tempfile.TemporaryDirectory() as fuori:
            with self.assertRaises(RuntimeError):
                pr._get_git_root(Path(fuori))

    def test_cartelle_di_runs(self):
        self.assertEqual(pr._get_runs_folders(self.root), [])
        self.cartella("Ai-Software-House-20261101-100000", 100)
        (self.root / "runs" / "file.log").write_text("x")
        trovate = pr._get_runs_folders(self.root)
        self.assertEqual([n for n, _ in trovate], ["Ai-Software-House-20261101-100000"])
        self.assertGreater(trovate[0][1], 99)

    def test_rami_e_worktree(self):
        git(self.root, "branch", "ai-house/prova")
        self.assertIn("ai-house/prova", pr._get_branches(self.root))
        self.assertIn("repo", pr._get_worktrees(self.root))
        with tempfile.TemporaryDirectory() as fuori:
            self.assertEqual(pr._get_branches(Path(fuori)), set())
            self.assertEqual(pr._get_worktrees(Path(fuori)), set())

    def test_piano_toglie_solo_le_vecchie_senza_ramo(self):
        for i in range(12):
            self.cartella(f"Ai-Software-House-202611{i + 1:02d}-100000", 100)
        piano = pr.piano_runs(self.root)
        self.assertEqual(piano, ["Ai-Software-House-20261101-100000", "Ai-Software-House-20261102-100000"])

    def test_esegui_toglie_salta_e_registra(self):
        vera = self.cartella("Ai-Software-House-20261101-100000", 100)
        scritte = []
        with mock.patch.object(pr.pa, "registra") as registra:
            righe = pr.esegui_runs(["Ai-Software-House-20261101-100000", "manca"], self.root, scritte.append)
        self.assertFalse(vera.exists())
        self.assertEqual(len(righe), 2)
        self.assertIn("non trovata", righe[1])
        registra.assert_called_once()

    def test_esegui_segnala_errore_di_cancellazione(self):
        self.cartella("Ai-Software-House-20261101-100000", 100)
        with mock.patch.object(pr.pa, "registra"), mock.patch.object(pr.shutil, "rmtree", side_effect=OSError("no")):
            righe = pr.esegui_runs(["Ai-Software-House-20261101-100000"], self.root, lambda _m: None)
        self.assertTrue(any("Errore eliminando" in r for r in righe))

    def test_esegui_senza_nomi_non_registra(self):
        with mock.patch.object(pr.pa, "registra") as registra:
            self.assertEqual(pr.esegui_runs([], self.root, lambda _m: None), [])
        registra.assert_not_called()


if __name__ == "__main__":
    unittest.main()
