import tempfile
import unittest
from pathlib import Path

from tools import fila_ordini_successori as f

OK = "finito 2026-11-11 19:05:39 ✅ approvato dopo 1 cicli (sessione 'x')"
NO = "finito 2026-11-23 21:32:47 ❌ Servizi non pronti: sistemali e rilancia."
BOCCIATO = "finito 2026-11-26 05:13:17 ⚠️ non approvato entro i cicli massimi dopo 6 cicli"


class TestSuccessori(unittest.TestCase):
    def test_senza_lettera(self):
        self.assertEqual(f.senza_lettera("sonar-sonar-22c-risposta-diretta"), "sonar-sonar-22-risposta-diretta")
        self.assertEqual(f.senza_lettera("macchina-stati-3a2-x"), "macchina-stati-3a2-x")

    def test_toglie_la_versione_vecchia(self):
        righe = ["sonar/sonar-22-risposta-diretta.txt", "sonar/sonar-22c-risposta-diretta.txt"]
        stato = {"sonar-sonar-22-risposta-diretta": NO, "sonar-sonar-22c-risposta-diretta": OK}
        trovati = f.da_togliere_da_elenco(righe, stato)
        self.assertEqual([r for r, _ in trovati], ["sonar/sonar-22-risposta-diretta.txt"])
        self.assertIn("22c", trovati[0][1])

    def test_non_toglie_se_il_successore_e_bocciato(self):
        righe = ["a-1.txt", "a-1b.txt"]
        stato = {"a-1": NO, "a-1b": BOCCIATO}
        self.assertEqual(f.da_togliere_da_elenco(righe, stato), [])

    def test_non_toglie_l_approvato_ne_quello_in_corso(self):
        righe = ["a-1.txt", "a-1b.txt", "a-1c.txt"]
        stato = {"a-1": OK, "a-1b": "avviato 2026-12-01 10:00:00", "a-1c": OK}
        self.assertEqual(f.da_togliere_da_elenco(righe, stato), [])

    def test_legge_la_cartella(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t)
            (cartella / "fila.txt").write_text("# nota\nb-2.txt\nb-2b.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text(f"b-2: {NO}\nb-2b: {OK}\n", encoding="utf-8")
            self.assertEqual([r for r, _ in f.da_togliere(cartella)], ["b-2.txt"])
            self.assertEqual(f.da_togliere(cartella / "manca"), [])


if __name__ == "__main__":
    unittest.main()
