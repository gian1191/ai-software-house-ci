"""consegne_sessione, ci_verde e fila_guardie: rami rari con finti comandi e cartelle temporanee."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ci_verde, consegne_sessione as cs, fila_guardie


class Consegne(unittest.TestCase):
    def test_righe_rotte_saltate_e_file_illeggibile(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            (cartella / "events.jsonl").write_text('{"type": "a"}\n\nrotta\n{"type": "b"}\n')
            self.assertEqual([e["type"] for e in cs._read_events(cartella)], ["a", "b"])
            with mock.patch.object(Path, "open", side_effect=OSError):
                self.assertEqual(cs._read_events(cartella), [])

    def test_ramo_dal_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok = subprocess.CompletedProcess([], 0, "ai/x\n", "")
            with mock.patch.object(cs.subprocess, "run", return_value=ok):
                self.assertEqual(cs._get_branch_from_worktree(Path(tmp)), "ai/x")
            staccato = subprocess.CompletedProcess([], 0, "HEAD\n", "")
            with mock.patch.object(cs.subprocess, "run", return_value=staccato):
                self.assertIsNone(cs._get_branch_from_worktree(Path(tmp)))
            with mock.patch.object(cs.subprocess, "run", side_effect=OSError):
                self.assertIsNone(cs._get_branch_from_worktree(Path(tmp)))

    def test_il_ramo_finisce_nel_documento(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            (runs / "s1").mkdir()
            (runs / "s1" / "events.jsonl").write_text(json.dumps({"type": "session_end", "outcome": "ok"}) + "\n")
            with mock.patch.object(cs, "_get_branch_from_worktree", return_value="ai/x"):
                testo = cs.consegna(runs, "s1").read_text()
        self.assertIn("**Ramo:** `ai/x`", testo)


class CiVerde(unittest.TestCase):
    def test_gh_risponde(self):
        giri = json.dumps([{"status": "completed", "conclusion": "success"}])
        with mock.patch.object(ci_verde.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, giri, "")) as run:
            self.assertEqual(ci_verde.stato_ci("abc", "o/r"), ci_verde.VERDE)
        self.assertIn("--repo", run.call_args.args[0])

    def test_gh_fallisce_o_manca(self):
        with mock.patch.object(ci_verde.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertEqual(ci_verde.stato_ci("abc"), ci_verde.SCONOSCIUTO)
        with mock.patch.object(ci_verde.subprocess, "run", side_effect=OSError):
            self.assertEqual(ci_verde.stato_ci("abc"), ci_verde.SCONOSCIUTO)
        with mock.patch.object(ci_verde.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "non json", "")):
            self.assertEqual(ci_verde.stato_ci("abc"), ci_verde.SCONOSCIUTO)


class FilaGuardie(unittest.TestCase):
    def test_ordine_non_trovato_e_bocciato_se_stesso(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fila_guardie.trova_ordine("zzz", Path(tmp)), ("", ""))
            self.assertEqual(fila_guardie.collegato_ai_bocciati("a", "testo", ["a", "fantasma"], Path(tmp)), "")

    def test_main_stampa_la_decisione(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("os.getcwd", return_value=tmp):
            ordine, stato = Path(tmp) / "o.txt", Path(tmp) / "stato.txt"
            ordine.write_text("testo")
            with mock.patch.object(fila_guardie, "decidi", return_value="esegui") as decidi, \
                    mock.patch("builtins.print") as stampa:
                self.assertEqual(fila_guardie.main(["x", "nome", str(ordine), str(stato)]), 0)
                stato.write_text("riga1\nriga2\n")
                fila_guardie.main(["x", "nome", str(ordine), str(stato)])
        stampa.assert_called_with("esegui")
        self.assertEqual(decidi.call_args.args[2], ["riga1", "riga2"])


if __name__ == "__main__":
    unittest.main()
