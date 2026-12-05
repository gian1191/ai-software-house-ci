import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unittest import mock

from tools import sonar_conteggio


def setUpModule():
    # il progetto privato: l'interruttore vero del Mac non deve cambiare l'esito
    spento = unittest.mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})
    spento.start()
    unittest.addModuleCleanup(spento.stop)


class TestSonarRiferimentoDaSolo(unittest.TestCase):
    def esegui(self, file_buono: Path, aperte: int) -> int:
        with mock.patch.object(sonar_conteggio, "FILE_BUONO", file_buono), \
                mock.patch.object(sonar_conteggio, "conta_aperte", return_value=aperte):
            return sonar_conteggio.main(["controlla"])

    def test_senza_numero_lo_ricorda(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_buono = Path(cartella) / "buono.txt"
            self.assertEqual(self.esegui(file_buono, 3), 0)
            self.assertEqual(file_buono.read_text(encoding="utf-8").strip(), "3")

    def test_se_scende_lo_abbassa(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_buono = Path(cartella) / "buono.txt"
            file_buono.write_text("3\n", encoding="utf-8")
            self.assertEqual(self.esegui(file_buono, 0), 0)
            self.assertEqual(file_buono.read_text(encoding="utf-8").strip(), "0")

    def test_se_sale_resta_e_segnala(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_buono = Path(cartella) / "buono.txt"
            file_buono.write_text("0\n", encoding="utf-8")
            self.assertEqual(self.esegui(file_buono, 2), 1)
            self.assertEqual(file_buono.read_text(encoding="utf-8").strip(), "0")


if __name__ == "__main__":
    unittest.main()
