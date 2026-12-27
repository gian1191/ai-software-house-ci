import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ci_verde, promozione_ci, promozione_passi as pp, promozione_verifica, promuovi


def schermo(funzione, *a, **k):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        risultato = funzione(*a, **k)
    return risultato, out.getvalue()


class Passo(unittest.TestCase):
    def test_fatto_fermato_e_saltato(self):
        self.assertIn("✓ A", schermo(pp.passo, "A", lambda: None)[1])
        self.assertIn("X B", schermo(pp.passo, "B", lambda: "rosso")[1])
        self.assertIn("✓ C", schermo(pp.passo, "C", lambda: "abc", controllo=False)[1])
        self.assertIn("- D: saltato", schermo(pp.passo, "D", None)[1])

    def test_errore_si_vede_e_risale(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(RuntimeError):
            pp.passo("E", mock.Mock(side_effect=RuntimeError("no")))
        self.assertIn("X E: non riuscito", out.getvalue())

    def test_durata(self):
        self.assertEqual((pp.durata(5), pp.durata(65)), ("5 s", "1 min 5 s"))


class Ci(unittest.TestCase):
    def test_righe_con_job_e_passi(self):
        risposte = [[{"databaseId": 7}], {"jobs": [{"name": "Test e controlli", "status": "in_progress", "steps": [
            {"name": "Stile", "status": "completed", "conclusion": "success"},
            {"name": "Sonar", "status": "queued"},
            {"name": "Tipi", "status": "completed", "conclusion": "failure"}]}]}]

        def esegui(cmd, **_):
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(risposte.pop(0)))

        self.assertEqual(pp.righe_ci("a", esegui), ["    * Test e controlli", "        ✓ Stile", "        - Sonar", "        X Tipi"])

    def test_gh_muto_o_strano_non_ferma(self):
        def rotto(cmd, **_):
            raise OSError("niente gh")

        self.assertEqual(pp.righe_ci("a", rotto), [])
        strano = lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, stdout='[{"altro": 1}]')
        self.assertEqual(pp.righe_ci("a", strano), [])

    def test_attesa_racconta_solo_le_novita(self):
        stati = [ci_verde.IN_CORSO, ci_verde.IN_CORSO, ci_verde.VERDE]

        def aspetta(c, stato):
            return [stato(c) for _ in range(3)][-1]

        esito, testo = schermo(pp.aspetta_ci, "abcdef123", aspetta=aspetta, stato=lambda c: stati.pop(0),
                               righe=lambda c: ["    * job"])
        self.assertEqual(esito, ci_verde.VERDE)
        self.assertEqual(testo.count("* job"), 1)
        self.assertIn("in corso, aspetto", testo)


class Prove(unittest.TestCase):
    def lancia(self, codice, **k):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "tests").mkdir()
            (Path(t) / "tests" / "test_a.py").write_text("", encoding="utf-8")
            return schermo(pp.lancia_prove, [sys.executable, "-c", codice, "discover"], t, **k)

    def test_avanzamento_coda_e_fallimenti(self):
        codice = ("import sys,time\n"
                  "print('⏳ In attesa', file=sys.stderr, flush=True)\n"
                  "time.sleep(0.3)\n"
                  "print('test_x (test_a.A.test_x) ... ok', file=sys.stderr, flush=True)\n"
                  "print('test_y (test_a.A.test_y) ... FAIL', file=sys.stderr, flush=True)\n"
                  "time.sleep(0.3)\n"
                  "sys.exit(1)\n")
        esito, testo = self.lancia(codice, timeout=30, battito=0.1)
        self.assertEqual(esito.returncode, 1)
        self.assertIn("test_y", esito.stderr)
        for pezzo in ("suite intera, 1 file", "⏳ In attesa", "nessuna prova ancora finita", "* test_a (1 di 1)",
                      "X test_y", "2 prove fatte, file 1 di 1", "prove finite"):
            self.assertIn(pezzo, testo)

    def test_tempo_scaduto_uccide_il_processo(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.lancia("import time; time.sleep(20)", timeout=0.3, battito=0.1)

    def test_esegui_passa_i_comandi_normali_e_segue_le_prove(self):
        with mock.patch.object(pp.subprocess, "run", return_value="r") as run, mock.patch.object(pp, "lancia_prove", return_value="p") as lancia:
            testo = schermo(pp.esegui_con_avanzamento, ["git", "archive", "x"])[1]
            testo += schermo(pp.esegui_con_avanzamento, ["py", "-m", "compileall"])[1]
            self.assertEqual(pp.esegui_con_avanzamento(["py", "-m", "tools.load_guard"], cwd="c", timeout=1), "p")
        self.assertEqual(run.call_count, 2)
        lancia.assert_called_once_with(["py", "-m", "tools.load_guard"], "c", 1)
        self.assertIn("estraggo", testo)
        self.assertIn("si legga", testo)


class Promuovi(unittest.TestCase):
    def test_promozione_riuscita_racconta_ogni_passo(self):
        def git(args, **_):
            return "vecchio\n" if args[0] == "rev-parse" and "^{tree}" in args[1] else "abc\n"

        with mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), \
                mock.patch.object(promuovi, "_git", git), \
                mock.patch.object(promuovi.ramo_cervello, "problema", return_value=None), \
                mock.patch("tools.promozione_elenco.modifiche", return_value=[]):
            esito, testo = schermo(promuovi.promuovi, pubblica=True, ci=lambda c: None, passi=pp.passo)
        self.assertIn("promosso in main", esito)
        for pezzo in ("✓ Controlli di GitHub", "- Analisi Sonar", "- Prove sui file", "✓ Scrittura in main"):
            self.assertIn(pezzo, testo)

    def test_main_collega_il_racconto(self):
        with mock.patch.object(promuovi, "promuovi", return_value="ok") as p:
            testo = schermo(promuovi.main, ["--pubblica", "--suite-intera"])[1]
        argomenti = p.call_args.kwargs
        self.assertIs(argomenti["passi"], pp.passo)
        with mock.patch.object(promozione_ci, "motivo", return_value=None) as motivo, \
                mock.patch.object(promozione_verifica, "verifica", return_value=None) as verifica:
            argomenti["ci"]("c")
            argomenti["verifica"]("albero")
        motivo.assert_called_once_with("c", aspetta=pp.aspetta_ci)
        verifica.assert_called_once_with("albero", mirati=False, esegui=pp.esegui_con_avanzamento)
        self.assertIn("--suite-intera", testo)


if __name__ == "__main__":
    unittest.main()
