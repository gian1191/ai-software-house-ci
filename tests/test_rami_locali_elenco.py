"""Copertura di tools/rami_locali.py: _git reale su un repository vero, elenco() e avvio da riga di comando."""
import io
import os
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import rami_locali


class GitRealeTest(unittest.TestCase):
    def test_git_restituisce_codice_e_testo(self):
        with tempfile.TemporaryDirectory() as tmp:
            codice, uscita = rami_locali._git(tmp, "init")
            self.assertEqual(codice, 0)
            self.assertIn("Initialized", uscita)
            codice, _ = rami_locali._git(tmp, "rev-parse", "HEAD")
            self.assertNotEqual(codice, 0)


class ElencoTest(unittest.TestCase):
    def _finto_git(self, risposte):
        def finto(cwd, *argomenti):
            return risposte[argomenti[0]]
        return finto

    def test_elenco_descrive_rami_con_lavoro_e_modifiche(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "work" / "uno").mkdir(parents=True)
            risposte = {
                "for-each-ref": (0, "ai/uno\nmain\nai/due"),
                "cherry": (0, "+ abc\n- def\n+ 123"),
                "status": (0, " M a.py\n?? b.py"),
                "merge-tree": (1, ""),
                "log": (0, "genitore\talbero\tlavoro di una sessione"),
            }
            with mock.patch.object(rami_locali, "_git", self._finto_git(risposte)), \
                    mock.patch.object(rami_locali, "contenuto_in_main", return_value=False):
                rami = rami_locali.elenco(tmp)
        self.assertEqual([r["tema"] for r in rami], ["uno", "due"])
        uno, due = rami
        self.assertEqual((uno["commit"], uno["modifiche"], uno["conflitto"], uno["cartella"]), (2, 2, True, True))
        self.assertEqual((due["modifiche"], due["cartella"]), (0, False))
        self.assertEqual((uno["casa"], due["casa"]), (False, False))

    def test_commit_gia_in_main_valgono_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            risposte = {"for-each-ref": (0, "ai/uno"), "cherry": (0, "+ abc"), "merge-tree": (0, "")}
            with mock.patch.object(rami_locali, "_git", self._finto_git(risposte)), \
                    mock.patch.object(rami_locali, "contenuto_in_main", return_value=True):
                rami = rami_locali.elenco(tmp)
        self.assertEqual(rami[0]["commit"], 0)
        self.assertFalse(rami[0]["conflitto"])


class AvvioTest(unittest.TestCase):
    def test_eseguito_come_programma_stampa_i_temi_pubblicabili(self):
        vecchia = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "work" / "pr-7").mkdir(parents=True)
            os.chdir(tmp)
            self.addCleanup(os.chdir, vecchia)
            with mock.patch("tools.ramo_in_main.contenuto_in_main", return_value=False), \
                    mock.patch("subprocess.run") as esegui, redirect_stdout(io.StringIO()) as uscita:
                esegui.side_effect = [
                    mock.Mock(returncode=0, stdout="ai/pr-7\n"),
                    mock.Mock(returncode=0, stdout="+ abc\n"),
                    mock.Mock(returncode=0, stdout=""),
                    mock.Mock(returncode=0, stdout=""),
                    # G63: il segno della casa, poi l'albero che il suo ramo darebbe
                    mock.Mock(returncode=0, stdout="genitore\talbero\tUnione PR 7 (ai-house/x)\n"),
                    mock.Mock(returncode=0, stdout="albero\n"),
                ]
                runpy.run_module("tools.rami_locali", run_name="__main__")
            os.chdir(vecchia)
        self.assertEqual(uscita.getvalue().strip(), "pr-7")


if __name__ == "__main__":
    unittest.main()
