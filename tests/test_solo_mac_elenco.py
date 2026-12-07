import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import solo_mac_elenco


RADICE = Path(__file__).resolve().parent.parent


class TestSoloMacElenco(unittest.TestCase):
    def test_cartella_finta(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "tools").mkdir()
            (r / "tests").mkdir()
            (r / "tools" / "a.py").write_text("x = 1\nsubprocess.run(['osascript'])\n")
            (r / "tools" / "b.sh").write_text("launchctl list\n")
            (r / "tools" / "c.py").write_text("osascript  # solo-mac: ok\n")
            (r / "tools" / "d.py").write_text("print('ciao')\n")
            (r / "tests" / "test_x.py").write_text("osascript\n")
            self.assertEqual(solo_mac_elenco.trova(r), {"tools/a.py": [2], "tools/b.sh": [1]})

    def test_main_scrive_la_guida(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "a.sh").write_text("caffeinate -i\n")
            self.assertEqual(solo_mac_elenco.main(r), 0)
            guida = (r / "docs/guida/pezzi-solo-mac.md").read_text()
            self.assertIn("`a.sh`: righe 1", guida)

    def test_il_totale_vero_non_supera_il_tetto(self):
        totale = len(solo_mac_elenco.trova(RADICE))
        self.assertLessEqual(totale, solo_mac_elenco.tetto(RADICE), "Nuovi pezzi solo-Mac: usa tools/sistema.py o segna «# solo-mac: ok»")


class TettoEAvvio(unittest.TestCase):
    def test_tetto_che_manca_o_non_si_legge_vale_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            self.assertEqual(solo_mac_elenco.tetto(r), 0)
            file = r / solo_mac_elenco.FILE_TETTO
            file.parent.mkdir(parents=True, exist_ok=True)
            for testo in ("", "tanti\n"):
                file.write_text(testo)
                self.assertEqual(solo_mac_elenco.tetto(r), 0)
            file.write_text("7\n")
            self.assertEqual(solo_mac_elenco.tetto(r), 7)

    def test_avvio_come_programma(self):
        # scrittura finta: l'avvio vero non deve cambiare la guida del progetto
        with mock.patch.dict(sys.modules), mock.patch.object(Path, "write_text", autospec=True) as scrive, \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.solo_mac_elenco", None)
            runpy.run_module("tools.solo_mac_elenco", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)
        destinazione, testo = scrive.call_args.args
        self.assertEqual(destinazione, RADICE / solo_mac_elenco.FILE_GUIDA)
        self.assertTrue(testo.startswith("# Pezzi solo per Mac"))


if __name__ == "__main__":
    unittest.main()
