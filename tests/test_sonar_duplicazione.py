import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sonar_duplicazione


class TestSonarDuplicazione(unittest.TestCase):
    def setUp(self):
        # il progetto privato: l'interruttore vero del Mac non deve cambiare l'esito
        spento = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})
        spento.start()
        self.addCleanup(spento.stop)

    def esegui(self, file_buono: Path, percentuale: float) -> int:
        with mock.patch.object(sonar_duplicazione, "FILE_BUONO", file_buono), \
                mock.patch.object(sonar_duplicazione, "leggi_percentuale", return_value=percentuale):
            return sonar_duplicazione.main(["controlla"])

    def test_peggiorato_solo_se_sale(self):
        self.assertTrue(sonar_duplicazione.peggiorato(0.3, 0.4))
        self.assertFalse(sonar_duplicazione.peggiorato(0.3, 0.3))
        self.assertFalse(sonar_duplicazione.peggiorato(0.3, 0.2))
        self.assertFalse(sonar_duplicazione.peggiorato(0.3, 0.30001))

    def test_senza_valore_lo_ricorda(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_buono = Path(cartella) / "buona.txt"
            self.assertEqual(self.esegui(file_buono, 0.3), 0)
            self.assertEqual(float(file_buono.read_text(encoding="utf-8")), 0.3)

    def test_se_scende_lo_abbassa_se_sale_segnala(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_buono = Path(cartella) / "buona.txt"
            file_buono.write_text("0.5\n", encoding="utf-8")
            self.assertEqual(self.esegui(file_buono, 0.2), 0)
            self.assertEqual(float(file_buono.read_text(encoding="utf-8")), 0.2)
            self.assertEqual(self.esegui(file_buono, 0.9), 1)
            self.assertEqual(float(file_buono.read_text(encoding="utf-8")), 0.2)

    def test_sonar_non_leggibile_esce_con_1_senza_errore(self):
        for errore in (KeyError("SONAR_TOKEN"), sonar_duplicazione.requests.RequestException("rete")):
            with mock.patch.object(sonar_duplicazione, "leggi_percentuale", side_effect=errore):
                self.assertEqual(sonar_duplicazione.main(["controlla"]), 1)


if __name__ == "__main__":
    unittest.main()
