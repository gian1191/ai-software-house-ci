import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sistema


class TestSistema(unittest.TestCase):
    def test_nome(self):
        self.assertEqual(sistema.nome("darwin"), "mac")
        self.assertEqual(sistema.nome("linux"), "linux")
        self.assertEqual(sistema.nome("win32"), "altro")

    def test_ha(self):
        self.assertFalse(sistema.ha("comando-che-non-esiste"))
        self.assertTrue(sistema.ha("python3") or sistema.ha("sh"))

    def test_cartella_registri_mac_e_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp)
            mac = sistema.cartella_registri(casa, "darwin")
            self.assertEqual(mac, casa / "Library" / "Logs")
            self.assertTrue(mac.is_dir())
            linux = sistema.cartella_registri(casa, "linux")
            self.assertEqual(linux, casa / ".local" / "state" / "ai-software-house" / "log")
            self.assertTrue(linux.is_dir())

    def test_gestore_servizi(self):
        self.assertEqual(sistema.gestore_servizi("darwin"), "launchd")
        with mock.patch.object(sistema, "ha", return_value=True):
            self.assertEqual(sistema.gestore_servizi("linux"), "systemd")
        with mock.patch.object(sistema, "ha", return_value=False):
            self.assertEqual(sistema.gestore_servizi("linux"), "nessuno")
            self.assertEqual(sistema.gestore_servizi("win32"), "nessuno")


if __name__ == "__main__":
    unittest.main()
