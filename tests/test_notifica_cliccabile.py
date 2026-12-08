import runpy
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import notifica_cliccabile as nc
from tools import notifica_mac

ARGV = ["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Ordine in attesa"',
        "-e", "end run", "riga: manca x"]
DIRETTO = ["osascript", "-e", 'display notification "ciao" with title "Casa: sessioni"']


class NotificaCliccabileTest(unittest.TestCase):
    def test_voce_nelle_forme_della_casa(self):
        self.assertEqual(nc.voce(ARGV), ("Ordine in attesa", "riga: manca x"))
        self.assertEqual(nc.voce(DIRETTO), ("Casa: sessioni", "ciao"))
        self.assertEqual(nc.voce(["osascript", "-e", 'display notification "solo"']), ("Casa", "solo"))
        self.assertIsNone(nc.voce(["osascript", "-e", "tell app x"]))
        self.assertIsNone(nc.voce(["ls"]))

    def test_file_comando_e_pulizia(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            adesso = datetime.now()  # data vera: i file hanno l'ora di oggi e una data fissa scade
            vecchio = cartella / "vecchio.txt"
            vecchio.write_text("x")
            nuovo = nc.sostituisci(DIRETTO, cartella, adesso, notifier="/x/tn")
            self.assertFalse(vecchio.exists() and adesso.timestamp() > vecchio.stat().st_mtime + 8 * 86400)
            self.assertEqual(nuovo[:5], ["/x/tn", "-title", "Casa: sessioni", "-message", "ciao"])
            file = Path(nuovo[-1].split('"Visual Studio Code" ')[1].strip("'"))
            self.assertIn("ciao", file.read_text())
            altro = nc.scrivi("Casa: sessioni", "due", cartella, adesso)
            self.assertNotEqual(file, altro)
            self.assertEqual(nc.pulisci(cartella, adesso.timestamp() + 8 * 86400), 3)

    def test_senza_notifier_resta_il_vecchio(self):
        with mock.patch("shutil.which", return_value=None), mock.patch.object(nc, "PERCORSI_FISSI", ()):
            self.assertIsNone(nc.sostituisci(DIRETTO))
        self.assertEqual(nc.principale(["ls"]), nc.NON_DISPONIBILE)

    def test_riga_di_comando(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(nc, "CARTELLA", Path(d)), \
                mock.patch("shutil.which", return_value="/x/tn"):
            corri = mock.Mock()
            self.assertEqual(nc.principale(DIRETTO, corri), 0)
            self.assertEqual(corri.call_args[0][0][0], "/x/tn")
            corri.side_effect = OSError
            self.assertEqual(nc.principale(DIRETTO, corri), nc.NON_DISPONIBILE)

    def test_manda_usa_il_cliccabile_e_ricade_sul_vecchio(self):
        corri = mock.Mock()
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_VERI", (corri,)), \
                mock.patch.object(notifica_mac, "verso_telegram") as tg, \
                mock.patch.object(nc, "sostituisci", return_value=["tn"]):
            notifica_mac.manda(DIRETTO, corri)
            corri.assert_called_once_with(["tn"])
            tg.assert_called_once_with(DIRETTO)
            corri.reset_mock(side_effect=True)
            corri.side_effect = [OSError, None]
            notifica_mac.manda(DIRETTO, corri)
            self.assertEqual(corri.call_args_list[1].args[0], DIRETTO)

    def test_telegram_in_ogni_forma(self):
        corri = mock.Mock()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(nc, "TELEGRAM", Path(d) / "tg.py"):
            self.assertEqual(nc.principale(["--telegram", *ARGV], corri), nc.NON_DISPONIBILE)
            (Path(d) / "tg.py").write_text("")
            self.assertEqual(nc.principale(["--telegram", *ARGV], corri), 0)
            self.assertEqual(corri.call_args[0][0][1:], ["invia", "Ordine in attesa", "riga: manca x"])
            self.assertEqual(nc.principale(["--telegram", "osascript", "-e", "tell app x"], corri), nc.NON_DISPONIBILE)
            corri.side_effect = OSError
            self.assertFalse(nc.inoltra_telegram(DIRETTO, corri))

    def test_testo_senza_virgolette_e_errori_di_disco(self):
        self.assertEqual(nc.voce(["osascript", "-e", "display notification ciao with title T"]), ("T", "ciao"))
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            (cartella / "a.txt").write_text("x")
            with mock.patch.object(Path, "unlink", side_effect=OSError):
                self.assertEqual(nc.pulisci(cartella, datetime(2030, 1, 1).timestamp()), 0)
            with mock.patch.object(nc, "scrivi", side_effect=OSError):
                self.assertIsNone(nc.sostituisci(DIRETTO, cartella, notifier="/x/tn"))

    def test_da_riga_di_comando(self):
        with mock.patch.object(sys, "argv", ["notifica_cliccabile.py", "ls"]), \
                mock.patch("shutil.which", return_value=None), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.notifica_cliccabile", run_name="__main__")
        self.assertEqual(uscita.exception.code, nc.NON_DISPONIBILE)

    def test_gli_script_shell_del_repo_non_chiamano_osascript_da_soli(self):
        tools = Path(__file__).resolve().parent.parent / "tools"
        da_soli = [f"{p.name}: {riga.strip()}" for p in tools.rglob("*.sh")
                   for riga in p.read_text(encoding="utf-8").splitlines()
                   if "osascript" in riga and not riga.lstrip().startswith("#") and "shim/osascript" not in riga]
        self.assertEqual(da_soli, [], "avvisa passando da ~/.house-notify/shim/osascript (terminal-notifier + Telegram)")


if __name__ == "__main__":
    unittest.main()
