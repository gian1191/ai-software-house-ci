import tempfile
import unittest
from pathlib import Path

from tools import rimetti_non_pronti as rm

NP = "finito 2026-11-23 22:00:00 ❌ Servizi non pronti: sistemali e rilancia."


class RimettiNonProntiTest(unittest.TestCase):
    def test_pausa_solo_non_pronti(self):
        righe, messi = rm.metti_in_pausa(["a.txt", "b/c.txt", "# x.txt"], [f"a: {NP}", "b-c: finito 2026-11-23 ✅ ok"])
        self.assertEqual(messi, ["a.txt"])
        self.assertEqual(righe, ["# a.txt (IN PAUSA non pronti)", "b/c.txt", "# x.txt"])

    def test_libera_due_per_giro(self):
        righe = ["# a.txt (IN PAUSA non pronti)", "# b.txt (IN PAUSA non pronti)", "# c.txt (IN PAUSA non pronti)"]
        nuove, liberati = rm.libera(righe)
        self.assertEqual(liberati, ["a.txt", "b.txt"])
        self.assertEqual(nuove, ["a.txt", "b.txt", "# c.txt (IN PAUSA non pronti)"])

    def test_libera_anche_se_la_fila_e_lunga(self):
        righe = [f"{n}.txt" for n in range(50)] + ["# a.txt (IN PAUSA non pronti)"]
        nuove, liberati = rm.libera(righe)
        self.assertEqual(liberati, ["a.txt"])
        self.assertEqual(nuove[-1], "a.txt")

    def test_commenti_normali_non_si_liberano(self):
        righe = ["# a.txt (IN ATTESA: dopo b)"]
        self.assertEqual(rm.libera(righe), (righe, []))

    def test_giro_senza_esegui_non_scrive(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "runs" / "cotti-ordini"
            cartella.mkdir(parents=True)
            (cartella / "fila.txt").write_text("a.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text(f"a: {NP}\n", encoding="utf-8")
            esito = rm.giro(Path(tmp), pausa=True, aperte=lambda: 1)
            self.assertEqual(esito, ["Metto in pausa a.txt."])
            self.assertEqual((cartella / "fila.txt").read_text(encoding="utf-8"), "a.txt\n")

    def test_giro_esegue_con_copia_e_notifica(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "runs" / "cotti-ordini"
            cartella.mkdir(parents=True)
            (cartella / "fila.txt").write_text("# a.txt (IN PAUSA non pronti)\n", encoding="utf-8")
            avvisi = []
            esito = rm.giro(Path(tmp), esegui_scrittura=True, aperte=lambda: 1, notifica=avvisi.append)
            self.assertEqual(esito, ["Rimetto in fila a.txt."])
            self.assertIn("a.txt", (cartella / "fila.txt").read_text(encoding="utf-8").splitlines())
            self.assertTrue((cartella / "fila.txt.prima-non-pronti").is_file())
            self.assertEqual(len(avvisi), 1)

    def test_con_5_pr_aperte_non_libera(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "runs" / "cotti-ordini"
            cartella.mkdir(parents=True)
            (cartella / "fila.txt").write_text("# a.txt (IN PAUSA non pronti)\n", encoding="utf-8")
            self.assertEqual(rm.giro(Path(tmp), esegui_scrittura=True, aperte=lambda: 5), ["Niente da fare."])

    def test_virgolette_nella_notifica(self):
        self.assertEqual(rm._tra_virgolette('a"b'), '"a\\"b"')


if __name__ == "__main__":
    unittest.main()
