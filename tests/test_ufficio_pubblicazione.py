import tempfile
import unittest
from pathlib import Path

from tools import ufficio_pubblicazione as pubblicazione

URL = "https://github.com/a/b/pull/74"


class TestUfficioPubblicazione(unittest.TestCase):
    def test_senza_richiesta(self):
        self.assertIsNone(pubblicazione.etichetta(None, []))

    def test_non_ancora_tentata_e_numeri_simili(self):
        self.assertEqual(pubblicazione.etichetta(URL, ["x PR 744 unita, ramo cancellato"]),
                         "approvata, non ancora pubblicata")

    def test_pubblicata(self):
        for riga in ("x PR 74 unita, ramo cancellato", "x PR 74 (ai-house/z): chiudi - già in main"):
            self.assertEqual(pubblicazione.etichetta(URL, [riga]), "pubblicata")

    def test_rifiutata_con_motivo(self):
        righe = ["SONAR BLOCCA: riga 28 scoperta", "x SALTATA: land PR 74 non riuscito (tentativo 1 di 3)"]
        self.assertIn("riga 28", pubblicazione.etichetta(URL, righe))
        self.assertIn("non è riuscita", pubblicazione.etichetta(URL, righe[1:]))
        self.assertIn("Revisore", pubblicazione.etichetta(URL, ["x SALTATA: Revisore non ha approvato PR 74 (y)"]))
        self.assertIn("documentazione", pubblicazione.etichetta(URL, ["x SALTATA: PR 74 bloccata, manca documentazione"]))

    def test_annota_solo_le_approvate(self):
        with tempfile.TemporaryDirectory() as cartella:
            runs = Path(cartella)
            schede = [{"status": "approvata", "pr_url": URL}, {"status": "in corso", "pr_url": URL}]
            self.assertNotIn("pubblicazione", pubblicazione.annota(schede, runs)[0])
            (runs / "cotti-ordini").mkdir()
            (runs / "cotti-ordini" / pubblicazione.REGISTRO).write_text("x PR 74 unita\n", encoding="utf-8")
            pubblicazione.annota(schede, runs)
            self.assertEqual(schede[0]["pubblicazione"], "pubblicata")
            self.assertNotIn("pubblicazione", schede[1])


if __name__ == "__main__":
    unittest.main()
