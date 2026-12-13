"""Test per tools/allinea_pr.py."""

import io
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tools import allinea_pr
from tools.allinea_pr import conta_commit_nuovi, conta_dal_ramo, da_trattare, decidi, sonar_peggiorato


class TestAllineaPr(unittest.TestCase):
    def test_da_trattare_salta_211_e_rami_non_della_casa_in_ordine(self):
        prs = [
            {"number": 209, "headRefName": "ai-house/x"},
            {"number": 211, "headRefName": "ai-house/y"},
            {"number": 150, "headRefName": "claude/z"},
            {"number": 201, "headRefName": "ai-house/w"},
        ]
        self.assertEqual([p["number"] for p in da_trattare(prs)], [201, 209])

    def test_decidi_chiude_se_gia_in_main(self):
        self.assertEqual(decidi(0, False, True)[0], "chiudi")

    def test_decidi_lascia_se_conflitto_o_non_verdi(self):
        self.assertEqual(decidi(2, True, True)[0], "lascia")
        self.assertEqual(decidi(2, False, False)[0], "lascia")

    def test_decidi_unisce_se_pronta(self):
        self.assertEqual(decidi(1, False, True)[0], "unisci")

    def test_decidi_con_conto_non_letto_lascia_e_non_chiude_mai(self):
        # C91: GitHub o git non rispondono, il conto non si legge: mai «chiudi» (caso vero PR 656, 1/12).
        for conflitto in (False, True):
            for verdi in (False, True):
                azione, motivo = decidi(None, conflitto, verdi, main_rosso=False)
                self.assertEqual(azione, "lascia")
                self.assertEqual(motivo, "non riesco a leggere il ramo: riprovo al prossimo giro")

    def test_conta_commit_nuovi_dall_uscita_di_git_cherry(self):
        self.assertEqual(conta_commit_nuovi("+ aaa\n- bbb\n+ ccc\n", 0), 2)
        self.assertEqual(conta_commit_nuovi("- bbb\n", 0), 0)
        self.assertEqual(conta_commit_nuovi("", 0), 0)

    def test_conta_commit_nuovi_none_se_git_cherry_fallisce(self):
        self.assertIsNone(conta_commit_nuovi("", 128))
        self.assertIsNone(conta_commit_nuovi("+ aaa\n", 1))

    def test_zero_vero_chiude_come_prima(self):
        self.assertEqual(decidi(conta_commit_nuovi("- bbb\n", 0), False, True), ("chiudi", "il lavoro è già in main"))

    def test_conta_dal_ramo_legge_git_cherry(self):
        fatto = subprocess.CompletedProcess([], 0, stdout="+ a\n+ b\n- c\n", stderr="")
        with mock.patch.object(allinea_pr.subprocess, "run", return_value=fatto) as run:
            self.assertEqual(conta_dal_ramo("sviluppo", "ai-house/x"), 2)
        self.assertEqual(run.call_args.args[0], ["git", "cherry", "origin/sviluppo", "origin/ai-house/x"])

    def test_conta_dal_ramo_none_se_git_fallisce_o_non_parte(self):
        fallito = subprocess.CompletedProcess([], 128, stdout="", stderr="fatal: unknown revision")
        with mock.patch.object(allinea_pr.subprocess, "run", return_value=fallito):
            self.assertIsNone(conta_dal_ramo("sviluppo", "ai-house/sparito"))
        for errore in (OSError("git manca"), subprocess.TimeoutExpired("git", 120)):
            with mock.patch.object(allinea_pr.subprocess, "run", side_effect=errore):
                self.assertIsNone(conta_dal_ramo("sviluppo", "ai-house/x"))

    def test_conta_dal_ramo_none_se_nome_vuoto_o_strano_senza_chiamare_git(self):
        # Caso vero PR 656: gh non aveva risposto e il nome del ramo era vuoto.
        with mock.patch.object(allinea_pr.subprocess, "run") as run:
            for base, ramo in (("sviluppo", ""), ("", "ai-house/x"), ("sviluppo", "--output=/tmp/x"), ("sviluppo", "a b")):
                self.assertIsNone(conta_dal_ramo(base, ramo))
        run.assert_not_called()

    def test_conta_dal_ramo_con_git_vero(self):
        # Rottura voluta con un git vero: il ramo della richiesta non è arrivato (fetch non riuscito) → None, non 0.
        with tempfile.TemporaryDirectory() as cartella:
            def git(*argomenti):
                subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@p", *argomenti],
                               cwd=cartella, check=True, capture_output=True)
            git("init", "-q", "-b", "sviluppo")
            git("commit", "-q", "--allow-empty", "-m", "base")
            git("update-ref", "refs/remotes/origin/sviluppo", "HEAD")
            self.assertIsNone(conta_dal_ramo("sviluppo", "ai-house/lavoro-vero", cartella))
            git("commit", "-q", "--allow-empty", "-m", "lavoro vero")
            git("update-ref", "refs/remotes/origin/ai-house/lavoro-vero", "HEAD")
            self.assertEqual(conta_dal_ramo("sviluppo", "ai-house/lavoro-vero", cartella), 1)
            self.assertEqual(conta_dal_ramo("sviluppo", "sviluppo", cartella), 0)

    def test_riga_di_comando_avviata_come_modulo(self):
        with mock.patch.object(sys, "argv", ["allinea_pr"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_module("tools.allinea_pr", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)

    def test_riga_di_comando_conta(self):
        uscita = io.StringIO()
        with mock.patch.object(allinea_pr, "conta_dal_ramo", return_value=3), redirect_stdout(uscita):
            self.assertEqual(allinea_pr.main(["conta", "sviluppo", "ai-house/x"]), 0)
        self.assertEqual(uscita.getvalue().strip(), "3")

    def test_riga_di_comando_conta_non_letto_stampa_none_ed_esce_con_1(self):
        uscita = io.StringIO()
        with mock.patch.object(allinea_pr, "conta_dal_ramo", return_value=None), redirect_stdout(uscita):
            self.assertEqual(allinea_pr.main(["conta", "sviluppo", ""]), 1)
        self.assertEqual(uscita.getvalue().strip(), "None")

    def test_riga_di_comando_sbagliata(self):
        errori = io.StringIO()
        with redirect_stderr(errori):
            self.assertEqual(allinea_pr.main([]), 2)
            self.assertEqual(allinea_pr.main(["chiudi", "a", "b"]), 2)
        self.assertIn("uso:", errori.getvalue())

    def test_sonar_peggiorato(self):
        self.assertTrue(sonar_peggiorato("success", "failure"))
        self.assertFalse(sonar_peggiorato("failure", "failure"))
        self.assertFalse(sonar_peggiorato("success", "success"))


if __name__ == "__main__":
    unittest.main()
