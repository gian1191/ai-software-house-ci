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

    def test_cartelle_controllate_sono_percorsi(self):
        self.assertTrue(all(isinstance(x, Path) for x in c.cartelle()))

    def test_file_illeggibile_si_salta(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.sh").write_text("echo", encoding="utf-8")
            with mock.patch.object(Path, "read_text", side_effect=OSError):
                self.assertEqual(c.trova([Path(d)]), [])

    def test_elenco_vuoto_toglie_lo_stato_e_non_avvisa(self):
        with tempfile.TemporaryDirectory() as d:
            stato = Path(d) / "stato.txt"
            stato.write_text("vecchio", encoding="utf-8")
            self.assertFalse(c.avvisa([], stato))
            self.assertFalse(stato.exists())

    def test_main_esce_con_uno_e_avvisa_su_richiesta(self):
        from unittest import mock
        with mock.patch.object(c, "trova", return_value=["/x/a.sh"]), mock.patch.object(c, "avvisa") as av:
            self.assertEqual(c.main([]), 1)
            av.assert_not_called()
            self.assertEqual(c.main(["--avvisa"]), 1)
            av.assert_called_once_with(["/x/a.sh"])
        with mock.patch.object(c, "trova", return_value=[]):
            self.assertEqual(c.main([]), 0)

    def test_avvio_da_riga_di_comando(self):
        import runpy
        import sys
        from unittest import mock
        with mock.patch.object(sys, "argv", ["controllo_canale_notifiche"]), mock.patch("pathlib.Path.rglob", return_value=[]):
            with self.assertRaises(SystemExit) as e:
                runpy.run_module("tools.controllo_canale_notifiche", run_name="__main__")
        self.assertEqual(e.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
