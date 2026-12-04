"""Copertura dei rami rari di tools/tetto_runs.py: errori del disco, git che fallisce, main da riga di comando."""
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import tetto_runs


def _risposta(codice: int = 0, out: str = "", err: str = ""):
    return mock.Mock(returncode=codice, stdout=out, stderr=err)


class PesoErroriTest(unittest.TestCase):
    def test_peso_con_errore_su_link_vale_zero(self):
        with mock.patch.object(Path, "is_symlink", side_effect=OSError("no")):
            self.assertEqual(tetto_runs.peso(Path("/qualunque")), 0)

    def test_peso_salta_file_che_non_si_legge(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_text("ciao")
            with mock.patch("os.lstat", side_effect=OSError("no")):
                self.assertEqual(tetto_runs.peso(Path(tmp)), 0)

    def test_peso_runs_senza_cartella_vale_zero(self):
        self.assertEqual(tetto_runs.peso_runs(Path("/non/esiste/mai")), 0)

    def test_cartelle_senza_cartella_e_lista_vuota(self):
        self.assertEqual(tetto_runs._cartelle(Path("/non/esiste/mai")), [])


class GitFallitoTest(unittest.TestCase):
    def test_worktree_registrati_con_git_rotto_e_vuoto(self):
        with mock.patch.object(tetto_runs.pulizia_automatica, "_run", return_value=_risposta(1)):
            self.assertEqual(tetto_runs._worktree_registrati(Path(".")), set())

    def test_worktree_registrati_legge_i_percorsi(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = f"worktree {tmp}\nHEAD abc\n"
            with mock.patch.object(tetto_runs.pulizia_automatica, "_run", return_value=_risposta(0, out)):
                self.assertEqual(tetto_runs._worktree_registrati(Path(".")), {Path(tmp).resolve()})

    def test_esegui_segnala_git_che_non_riesce_a_togliere(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "wt"
            cartella.mkdir()
            with mock.patch.object(tetto_runs, "_worktree_registrati", return_value={cartella.resolve()}), \
                    mock.patch.object(tetto_runs.pulizia_automatica, "_run", return_value=_risposta(1, "", "boom")):
                righe = tetto_runs.esegui([("motivo", cartella, 10)], Path(tmp))
            self.assertIn("Non ho potuto togliere wt", righe[0])
            self.assertIn("boom", righe[0])

    def test_esegui_senza_messaggio_di_git_usa_quello_generico(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "wt"
            cartella.mkdir()
            with mock.patch.object(tetto_runs, "_worktree_registrati", return_value={cartella.resolve()}), \
                    mock.patch.object(tetto_runs.pulizia_automatica, "_run", return_value=_risposta(1)):
                righe = tetto_runs.esegui([("motivo", cartella, 10)], Path(tmp))
            self.assertIn("git worktree remove non riuscito", righe[0])


class PassoPredefinitiTest(unittest.TestCase):
    def test_passo_usa_le_guardie_predefinite(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs"
            giorno = runs / "cestino-sessioni" / "20260101" / "sess"
            giorno.mkdir(parents=True)
            (giorno / "f.bin").write_bytes(b"x" * 100)
            sessione = runs / (tetto_runs.PREFISSO + "a-vecchia")
            (sessione / "worktree").mkdir(parents=True)
            (sessione / "finished").write_text("")
            nuove = [runs / (tetto_runs.PREFISSO + f"n{i}") for i in range(6)]
            for n in nuove:
                n.mkdir()
            with mock.patch.object(tetto_runs.pulizia_cestino, "sessione_protetta", return_value=True) as prot, \
                    mock.patch.object(tetto_runs, "worktree_senza_perdite", return_value=True) as sic:
                righe = tetto_runs.passo(Path(tmp), applica=False, tetto=0)
            self.assertTrue(righe)
            prot.assert_called()
            sic.assert_called()


class MainTest(unittest.TestCase):
    def test_main_sotto_il_tetto(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print") as stampa:
            self.assertEqual(tetto_runs.main(["--simula", "--cwd", tmp]), 0)
        stampa.assert_called_with("runs/ è sotto il tetto.")

    def test_eseguito_come_programma_esce_con_zero(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("sys.argv", ["tetto_runs", "--simula", "--cwd", tmp]):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_module("tools.tetto_runs", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
