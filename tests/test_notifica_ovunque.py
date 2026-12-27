"""O03: `notifica_mac.manda_ovunque`, l'avviso che arriva sia sul Mac sia dove il Mac non c'è.

Sistema, comandi presenti, script di Telegram e chiavi sono tutti finti: l'esito è uguale sul Mac e su Linux.
"""
import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import notifica_cliccabile, notifica_mac, sistema, visual_office

FINTO = "finto"  # un valore inventato: basta che non sia vuoto
CHIAVI = {"TELEGRAM_BOT_TOKEN": FINTO, "TELEGRAM_CHAT_ID": "1"}
NIENTE_SCRIPT = Path("/percorso/che/non/esiste/telegram_notifica.py")


class Base(unittest.TestCase):
    def computer(self, nome: str, telegram: bool = True, comandi: bool = True) -> None:
        for toppa in (mock.patch.object(sistema, "nome", return_value=nome),
                      mock.patch.object(sistema, "ha", return_value=comandi),
                      mock.patch.object(notifica_mac, "TELEGRAM", NIENTE_SCRIPT),
                      mock.patch.dict(os.environ, CHIAVI if telegram else {}, clear=True),
                      mock.patch.object(notifica_cliccabile, "PERCORSI_FISSI", ()),
                      mock.patch.object(notifica_cliccabile.shutil, "which", return_value=None)):
            toppa.start()
            self.addCleanup(toppa.stop)

    def manda(self, *argomenti, **opzioni) -> tuple[str, str]:
        registro = io.StringIO()
        with contextlib.redirect_stderr(registro):
            esito = notifica_mac.manda_ovunque(*argomenti, **opzioni)
        return esito, registro.getvalue()


class SulMac(Base):
    def test_parte_osascript_con_titolo_e_testo_come_argomenti(self):
        self.computer("mac")
        finto = mock.Mock(return_value=SimpleNamespace(returncode=0))
        esito, _ = self.manda("Casa: prova", 'riga "uno"', finto)
        self.assertEqual(esito, "mac")
        comando = finto.call_args.args[0]
        self.assertEqual(comando[0], "osascript")  # solo-mac: ok (comando finto della prova)
        self.assertEqual(notifica_cliccabile.voce(comando), ("Casa: prova", 'riga "uno"'))
        self.assertEqual(notifica_mac.titolo_e_testo(comando), ("Casa: prova", 'riga "uno"'))
        self.assertNotIn('riga "uno"', " ".join(comando[:-2]))

    def test_se_non_parte_risponde_nessuno(self):
        self.computer("mac")
        self.assertEqual(self.manda("T", "t", mock.Mock(return_value=SimpleNamespace(returncode=1)))[0], "nessuno")
        for errore in (OSError("no"), subprocess.SubprocessError("no")):
            self.assertEqual(self.manda("T", "t", mock.Mock(side_effect=errore))[0], "nessuno")

    def test_mac_senza_il_comando_va_su_telegram(self):
        self.computer("mac", comandi=False)
        finto = mock.Mock(return_value=SimpleNamespace(returncode=0))
        self.assertEqual(self.manda("T", "t", finto)[0], "telegram")


class DoveNonCeIlMac(Base):
    def test_va_solo_a_telegram_e_lo_scrive_nel_registro(self):
        self.computer("linux")
        finto = mock.Mock(return_value=SimpleNamespace(returncode=0))
        esito, registro = self.manda("Casa: prova", "ciao", finto)
        self.assertEqual(esito, "telegram")
        self.assertIn("avviso mandato solo su Telegram", registro)
        finto.assert_called_once()
        self.assertEqual(finto.call_args.args[0],
                         [sys.executable, "-m", "tools.telegram_notifica", "invia", "Casa: prova", "ciao"])
        self.assertEqual(finto.call_args.kwargs["timeout"], notifica_mac.TEMPO_NOTIFICA)
        self.assertEqual(finto.call_args.kwargs["cwd"], str(notifica_mac.RADICE))

    def test_con_popen_parte_senza_le_opzioni_di_run(self):
        self.computer("linux")
        with mock.patch.object(subprocess, "Popen") as apri:
            esito, _ = self.manda("T", "t", subprocess.Popen, stdout=subprocess.DEVNULL)
        self.assertEqual(esito, "telegram")
        self.assertEqual(apri.call_args.kwargs, {"stdout": subprocess.DEVNULL, "cwd": str(notifica_mac.RADICE)})

    def test_senza_telegram_nessuno_e_nessun_errore(self):
        self.computer("linux", telegram=False)
        finto = mock.Mock()
        esito, registro = self.manda("T", "t", finto)
        self.assertEqual(esito, "nessuno")
        self.assertIn("Telegram non è configurato", registro)
        finto.assert_not_called()

    def test_telegram_che_non_prende_o_si_rompe(self):
        self.computer("linux")
        for finto in (mock.Mock(return_value=SimpleNamespace(returncode=1)), mock.Mock(side_effect=OSError("no")),
                      mock.Mock(side_effect=subprocess.SubprocessError("no"))):
            esito, registro = self.manda("T", "t", finto)
            self.assertEqual(esito, "nessuno")
            self.assertIn("Telegram non l'ha preso", registro)

    def test_con_il_vero_subprocess_nelle_prove_non_parte_niente(self):
        self.computer("linux")
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=True) as prova:
            self.assertEqual(self.manda("T", "t")[0], "nessuno")
        prova.assert_called_once_with()

    def test_ufficio_non_lancia_osascript(self):
        self.computer("linux")
        with mock.patch.object(visual_office.subprocess, "Popen") as apri:
            visual_office.mac_notify("T" * 100, "testo")
        comando = apri.call_args.args[0]
        self.assertNotIn("osascript", comando)  # solo-mac: ok (controllo che non parta)
        self.assertEqual(comando[-3:], ["invia", "T" * 80, "testo"])
        with mock.patch.object(visual_office.subprocess, "Popen", side_effect=OSError), \
                contextlib.redirect_stderr(io.StringIO()):
            visual_office.mac_notify("T", "t")


if __name__ == "__main__":
    unittest.main()
