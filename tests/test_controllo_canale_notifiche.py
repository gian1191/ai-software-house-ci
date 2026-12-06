# prova-di-regola
"""Regola bloccante: nessuna notifica del Mac fuori dal canale unico (shim o notifica_mac.manda)."""
import tempfile
import unittest
from pathlib import Path

from tools import controllo_canale_notifiche as c

FRASE = "display " "notification"


class CanaleUnicoTest(unittest.TestCase):
    def test_il_vecchio_canale_e_colpevole(self):
        self.assertTrue(c.colpevole(f"osascript -e '{FRASE} \"x\"'"))

    def test_lo_shim_e_il_canale_giusto(self):
        self.assertFalse(c.colpevole(f'export PATH="$HOME/.house-notify/shim:$PATH"\nosascript -e \'{FRASE} "x"\''))
        self.assertFalse(c.colpevole(f"notifica_mac.manda(['{FRASE}'])"))

    def test_il_repo_non_ha_notifiche_fuori_canale(self):
        self.assertEqual(c.trova([c.RADICE / "tools", c.RADICE / "scripts"]), [])

    def test_trova_e_avvisa_una_volta_sola(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "vecchio.sh").write_text(f"osascript -e '{FRASE} \"x\"'", encoding="utf-8")
            (Path(d) / "vecchio.sh.bak-1").write_text(f"osascript -e '{FRASE} \"x\"'", encoding="utf-8")
            colpevoli = c.trova([Path(d)])
            self.assertEqual([Path(x).name for x in colpevoli], ["vecchio.sh"])
            stato = Path(d) / "stato.txt"
            from unittest import mock
            with mock.patch("tools.notifica_mac.manda") as manda:
                self.assertTrue(c.avvisa(colpevoli, stato))
                self.assertFalse(c.avvisa(colpevoli, stato))
            self.assertEqual(manda.call_count, 1)
            self.assertIn("\\n", manda.call_args[0][0][-1])


if __name__ == "__main__":
    unittest.main()
