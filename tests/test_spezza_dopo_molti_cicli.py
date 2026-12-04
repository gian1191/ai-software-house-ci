import unittest

from tools.spezza_dopo_bocciature import azione

RIGA = "nrt-1-elenco: finito 2026-11-21 13:27:25 ⚠️ non approvato entro i cicli massimi dopo {n} cicli (sessione 'Ai-Soft"


class SpezzaDopoMoltiCicli(unittest.TestCase):
    def test_una_bocciatura_dopo_15_cicli_spezza(self):
        righe = ["nrt-1-elenco: avviato 2026-11-21 12:46:44", RIGA.format(n=15)]
        self.assertEqual(azione("nrt-1-elenco", righe), "spezza")

    def test_una_bocciatura_dopo_7_cicli_esegue(self):
        self.assertEqual(azione("nrt-1-elenco", [RIGA.format(n=7)]), "esegui")

    def test_13_cicli_esegue_e_14_spezza(self):
        self.assertEqual(azione("nrt-1-elenco", [RIGA.format(n=13)]), "esegui")
        self.assertEqual(azione("nrt-1-elenco", [RIGA.format(n=14)]), "spezza")

    def test_se_poi_e_approvato_esegue(self):
        righe = [RIGA.format(n=15), "nrt-1-elenco: finito 2026-11-22 10:00:00 ✅ approvato dopo 3 cicli"]
        self.assertEqual(azione("nrt-1-elenco", righe), "esegui")

    def test_non_si_confonde_con_nomi_simili(self):
        self.assertEqual(azione("nrt-1", [RIGA.format(n=15)]), "esegui")


if __name__ == "__main__":
    unittest.main()
