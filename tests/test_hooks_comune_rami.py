"""tools/hooks/comune.py: risposte dell'hook, lettura del ramo base, git, evento da stdin, cartella di stato."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tools.hooks import comune


class RispondiTest(unittest.TestCase):
    def test_via_libera_e_avviso(self):
        self.assertEqual(comune.rispondi("PreToolUse", None), (0, "", ""))
        codice, out, _ = comune.rispondi("PreToolUse", ("avvisa", "occhio è"))
        self.assertEqual((codice, json.loads(out)), (0, {"systemMessage": "occhio è"}))

    def test_stop(self):
        codice, out, _ = comune.rispondi("Stop", ("blocca", "no"))
        self.assertEqual((codice, json.loads(out)), (0, {"decision": "block", "reason": "no"}))
        self.assertEqual(comune.rispondi("Stop", ("chiedi", "boh")), (0, "", ""))

    def test_pre_uso_blocca_chiede_e_sconosciuta(self):
        self.assertEqual(comune.rispondi("PreToolUse", ("blocca", "no")), (2, "", "no"))
        codice, out, _ = comune.rispondi(None, ("chiedi", "sicuro?"))
        dati = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((codice, dati["hookEventName"], dati["permissionDecision"]), (0, "PreToolUse", "ask"))
        self.assertEqual(comune.rispondi("PreToolUse", ("altro", "x")), (0, "", ""))


class RiferimentoTest(unittest.TestCase):
    def senza_unittest(self):
        moduli = dict(sys.modules)
        moduli.pop("unittest")
        return mock.patch.dict(sys.modules, moduli, clear=True)

    def test_dalla_variabile(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            self.assertEqual(comune.riferimento(), "origin/sviluppo")
        with mock.patch.dict(os.environ, {"RAMO_BASE": "no spazi!"}):
            self.assertEqual(comune.riferimento(), "origin/main")

    def test_dal_file_dell_interruttore(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, ".git"))
            os.makedirs(os.path.join(t, "runs"))
            with open(os.path.join(t, "runs", "ramo-base.txt"), "w") as f:
                f.write("sviluppo\n")
            esito = subprocess.CompletedProcess([], 0, os.path.join(t, ".git") + "\n", "")
            with mock.patch.dict(os.environ, {"RAMO_BASE": ""}), self.senza_unittest(), \
                    mock.patch.object(comune.subprocess, "run", return_value=esito):
                self.assertEqual(comune.riferimento(), "origin/sviluppo")

    def test_file_mancante_o_git_assente(self):
        with tempfile.TemporaryDirectory() as t:
            esito = subprocess.CompletedProcess([], 0, os.path.join(t, ".git") + "\n", "")
            with mock.patch.dict(os.environ, {"RAMO_BASE": ""}), self.senza_unittest(), \
                    mock.patch.object(comune.subprocess, "run", return_value=esito):
                self.assertEqual(comune.riferimento(), "origin/main")
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}), self.senza_unittest(), \
                mock.patch.object(comune.subprocess, "run", side_effect=OSError):
            self.assertEqual(comune.riferimento(), "origin/main")


class GitTest(unittest.TestCase):
    def test_git(self):
        ok = subprocess.CompletedProcess([], 0, " uscita \n", "")
        with mock.patch.object(comune.subprocess, "run", return_value=ok) as run:
            self.assertEqual(comune.git(None, "status"), "uscita")
        self.assertEqual(run.call_args.args[0][:3], ["git", "-C", "."])
        errore = subprocess.CompletedProcess([], 1, "x", "")
        with mock.patch.object(comune.subprocess, "run", return_value=errore):
            self.assertEqual(comune.git("/x", "status"), "")
        with mock.patch.object(comune.subprocess, "run", side_effect=OSError):
            self.assertEqual(comune.git("/x", "status"), "")


class EseguiTest(unittest.TestCase):
    def lancia(self, ingresso, da_evento):
        with mock.patch.object(sys, "stdin", io.StringIO(ingresso)), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            with self.assertRaises(SystemExit) as c:
                comune.esegui(da_evento)
        return c.exception.code, out.getvalue(), err.getvalue()

    def test_blocca_stampa_il_motivo(self):
        evento = json.dumps({"hook_event_name": "PreToolUse"})
        self.assertEqual(self.lancia(evento, lambda e: ("blocca", "no")), (2, "", "no\n"))

    def test_avviso_stampa_su_stdout(self):
        codice, out, _ = self.lancia("{}", lambda e: ("avvisa", "ciao"))
        self.assertEqual((codice, json.loads(out)), (0, {"systemMessage": "ciao"}))

    def test_input_rotto_o_non_dizionario_o_hook_che_scoppia_va_via_libera(self):
        self.assertEqual(self.lancia("non json", lambda e: None)[0], 0)
        self.assertEqual(self.lancia("[1]", lambda e: ("blocca", "x"))[0], 0)
        self.assertEqual(self.lancia("{}", mock.Mock(side_effect=RuntimeError))[0], 0)


class CampiTest(unittest.TestCase):
    def test_campo(self):
        self.assertEqual(comune.campo({"tool_input": {"command": "ls"}}, "command"), "ls")
        self.assertEqual(comune.campo({"tool_input": {"command": 5}}, "command"), "")
        self.assertEqual(comune.campo({"tool_input": "x"}, "command"), "")
        self.assertEqual(comune.campo({}, "command"), "")

    def test_stato_dir(self):
        with tempfile.TemporaryDirectory() as t:
            nuova = os.path.join(t, "a", "b")
            with mock.patch.dict(os.environ, {"HOOK_STATO": nuova}):
                self.assertEqual(comune.stato_dir(), nuova)
            self.assertTrue(os.path.isdir(nuova))
            with mock.patch.dict(os.environ, {"HOOK_STATO": "", "HOME": t}):
                self.assertEqual(comune.stato_dir(), os.path.join(t, ".claude", "hook-stato"))


if __name__ == "__main__":
    unittest.main()
