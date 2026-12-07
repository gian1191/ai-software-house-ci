import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
