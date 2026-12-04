import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_automatica


class RegistroTettoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "pulizia-automatica.log"
        patch = mock.patch("tools.pulizia_automatica.file_registro", return_value=self.log)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_tengo_uguale_si_scrive_una_volta(self):
        pulizia_automatica.registra(Path("."), ["Tengo la sessione s1: x."])
        pulizia_automatica.registra(Path("."), ["Tengo la sessione s1: x."])
        self.assertEqual(self.log.read_text().count("Tengo la sessione s1: x."), 1)

    def test_tengo_diverso_si_scrive(self):
        pulizia_automatica.registra(Path("."), ["Tengo la sessione s1: x."])
        pulizia_automatica.registra(Path("."), ["Tengo la sessione s1: y."])
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

    def test_tolgo_si_scrive_sempre(self):
        pulizia_automatica.registra(Path("."), ["Tolgo la sessione s1: x."])
        pulizia_automatica.registra(Path("."), ["Tolgo la sessione s1: x."])
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

    def test_oltre_il_tetto_nasce_la_copia(self):
        self.log.write_text("x" * (2 * 1024 * 1024 + 1))
        pulizia_automatica.registra(Path("."), ["Tolgo la sessione s1: x."])
        self.assertTrue(self.log.with_name(self.log.name + ".1").exists())
        self.assertEqual(len(self.log.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
