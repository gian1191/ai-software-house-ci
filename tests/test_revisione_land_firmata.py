import io
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from tools import revisione_firma, revisione_land_firmata


def MISURA(_tema):  # B32: commit e impronta del lavoro, qui fissi
    return "commit123", "impronta456"


class TestRevisioneLandFirmata(unittest.TestCase):

    @patch("tools.revisione_firma.verifica")
    def test_comando_senza_land_restituisce_none_e_non_chiama_verifica(self, mock_verifica):
        # Comando costruito in due pezzi come richiesto
        comando = "bash tools/session_sync.sh " + "sync"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", MISURA, b"chiave")
        self.assertIsNone(risultato)
        mock_verifica.assert_not_called()

    @patch("tools.revisione_firma.verifica")
    def test_land_con_verifica_ok_restituisce_none(self, mock_verifica):
        mock_verifica.return_value = (True, "")
        comando = "bash tools/session_sync.sh " + "land uno"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", MISURA, b"chiave")
        self.assertIsNone(risultato)
        mock_verifica.assert_called_once_with("/tmp/radice", "uno", "commit123", "impronta456", b"chiave")

    @patch("tools.revisione_firma.verifica")
    def test_land_con_verifica_fallita_restituisce_blocco_con_messaggio(self, mock_verifica):
        mock_verifica.return_value = (False, "firma diversa")
        comando = "bash tools/session_sync.sh " + "land uno"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", MISURA, b"chiave")
        
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("firma diversa", risultato[1])
        self.assertIn("Rilancia il Revisore", risultato[1])
        mock_verifica.assert_called_once_with("/tmp/radice", "uno", "commit123", "impronta456", b"chiave")

    @patch("tools.revisione_firma.verifica")
    def test_tema_estrato_correttamente_e_passato_a_verifica(self, mock_verifica):
        mock_verifica.return_value = (True, "")
        comando = "bash tools/session_sync.sh " + "land tema_complesso.123"
        revisione_land_firmata.controlla(comando, "/tmp/radice", MISURA, b"chiave")
        
        # Verifica che il tema passato a verifica sia esattamente quello estratto dalla regex
        args, _ = mock_verifica.call_args
        self.assertEqual(args[1], "tema_complesso.123")


def _git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


class VerificaDaRigaDiComando(unittest.TestCase):
    """B32: la verifica che il land chiede da riga di comando, con git vero: commit e diff letti in work/<tema>."""

    CHIAVE = b"c" * 32

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b32-riga-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.radice = self.tmp / "casa"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.radice)], check=True)
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            _git(self.radice, "config", *cfg)
        (self.radice / "base.txt").write_text("base\n")
        _git(self.radice, "add", "-A")
        _git(self.radice, "commit", "-q", "-m", "base")
        self.wt = self.radice / "work" / "tema"
        _git(self.radice, "worktree", "add", "-q", "-b", "ai/tema", str(self.wt))
        (self.wt / "lavoro.txt").write_text("lavoro\n")
        _git(self.wt, "add", "-A")
        _git(self.wt, "commit", "-q", "-m", "lavoro")
        self.file_chiave = self.tmp / "revisore.key"
        self.file_chiave.write_bytes(self.CHIAVE)
        ambiente = patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.file_chiave)})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def firma(self, approvato=True):
        commit = _git(self.wt, "rev-parse", "HEAD").strip()
        impronta = revisione_firma.impronta(_git(self.wt, "diff", "main...HEAD"))
        revisione_firma.scrivi(str(self.radice), "tema", commit, impronta, {"approvato": approvato}, self.CHIAVE)

    def lancia(self, *argv):
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            codice = revisione_land_firmata.main(list(argv))
        return codice, uscita.getvalue().strip()

    def test_revisione_valida_stampa_la_riga_e_esce_con_zero(self):
        self.firma()
        self.assertEqual(self.lancia(str(self.radice), "tema", "main"), (0, revisione_land_firmata.VALIDA))

    def test_misura_legge_commit_e_diff_del_lavoro(self):
        commit, impronta = revisione_land_firmata.misura(str(self.radice), "main")("tema")
        self.assertEqual(commit, _git(self.wt, "rev-parse", "HEAD").strip())
        self.assertEqual(impronta, revisione_firma.impronta(_git(self.wt, "diff", "main...HEAD")))

    def test_revisione_bocciata_e_un_no(self):
        self.firma(approvato=False)
        codice, testo = self.lancia(str(self.radice), "tema", "main")
        self.assertEqual(codice, 1)
        self.assertTrue(testo.startswith("Revisione firmata non valida per 'tema': "), testo)

    def test_cartella_di_lavoro_che_non_ce_e_un_no(self):
        codice, testo = self.lancia(str(self.radice), "altro", "main")
        self.assertEqual(codice, 1)
        self.assertIn("non riesco a leggere il lavoro in work/altro", testo)

    def test_cartella_semplice_non_vale_come_lavoro(self):
        (self.radice / "work" / "semplice").mkdir()
        with self.assertRaises(RuntimeError):
            revisione_land_firmata.misura(str(self.radice), "main")("semplice")
        self.assertEqual(self.lancia(str(self.radice), "semplice", "main")[0], 1)

    def test_chiave_illeggibile_e_un_no(self):
        self.firma()
        os.environ["REVISORE_CHIAVE"] = str(self.tmp)  # una cartella: non si legge come chiave
        self.assertIsNone(revisione_land_firmata.chiave())
        self.assertEqual(self.lancia(str(self.radice), "tema", "main")[0], 1)

    def test_argomenti_sbagliati_mostrano_l_uso(self):
        for argv in ((), ("r", "tema"), ("r", "-tema", "main"), ("r", "tema", "--opzione")):
            codice, testo = self.lancia(*argv)
            self.assertEqual(codice, 2, argv)
            self.assertTrue(testo.startswith("uso: "), testo)

    def test_lanciato_come_modulo_esce_con_il_codice_di_main(self):
        self.firma()
        with patch.object(sys, "argv", ["revisione_land_firmata", str(self.radice), "tema", "main"]), \
                redirect_stdout(io.StringIO()), warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore", RuntimeWarning)  # il modulo è già importato in alto: qui è voluto
            runpy.run_module("tools.revisione_land_firmata", run_name="__main__", alter_sys=True)
        self.assertEqual(uscita.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
