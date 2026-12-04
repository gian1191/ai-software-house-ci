import tempfile
import unittest
from pathlib import Path

from tools import sblocca_attese

LOG = "Unione PR 9 (ai-house/S1)\nUnione PR 10 (ai-house/S2)\n"


class TestSbloccaAttese(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        self.cartella = self.runs / "cotti-ordini"
        self.cartella.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def scrivi(self, fila: str, stato: str):
        (self.cartella / "fila.txt").write_text(fila, encoding="utf-8")
        (self.cartella / "fila-stato.txt").write_text(stato, encoding="utf-8")

    def fila(self):
        return (self.cartella / "fila.txt").read_text(encoding="utf-8").splitlines()

    def test_dipendenze_semplici_e_multiple(self):
        self.assertEqual(sblocca_attese.dipendenze("parte solo dopo che a/1 è unita in main; poi togliere il #"), ["a/1"])
        self.assertEqual(sblocca_attese.dipendenze("dopo 2a e sonar-22b in main; poi togliere il #"), ["2a", "sonar-22b"])
        self.assertEqual(sblocca_attese.dipendenze("dopo x, y e z sono unite in main"), ["x", "y", "z"])

    def test_completare_non_si_sblocca(self):
        self.assertIsNone(sblocca_attese.dipendenze("dopo a in main; completare il SEARCH; poi togliere il #"))
        self.assertIsNone(sblocca_attese.dipendenze("niente di chiaro"))

    def test_sblocca_quando_la_dipendenza_e_in_main(self):
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main; poi togliere il #)\n",
                    "a-1: finito 2026-01-01 ✅ approvato dopo 1 cicli (sessione 'S1')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), ["a/2.txt"])
        self.assertEqual(self.fila(), ["a/1.txt", "a/2.txt"])

    def test_non_sblocca_se_non_e_in_main(self):
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main)\n",
                    "a-1: finito 2026-01-01 ✅ approvato dopo 1 cicli (sessione 'S1')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, "Unione PR 1 (ai-house/ALTRA)\n"), [])
        self.assertIn("# a/2.txt", self.fila()[1])

    def test_non_sblocca_se_non_approvato(self):
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main)\n", "a-1: finito 2026-01-01 \n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), [])

    def test_serve_ogni_dipendenza(self):
        self.scrivi("a/1.txt\nb/1.txt\n# c/1.txt (IN ATTESA: dopo a/1 e b/1 in main)\n",
                    "a-1: finito x ✅ approvato dopo 1 cicli (sessione 'S1')\nb-1: finito x ✅ approvato dopo 1 cicli (sessione 'S3')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), [])

    def test_nome_dubbio_non_si_sblocca(self):
        self.scrivi("a/1-x.txt\nb/1-y.txt\n# c/9.txt (IN ATTESA: dopo 1 in main)\n",
                    "a-1-x: finito x ✅ approvato dopo 1 cicli (sessione 'S1')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), [])

    def test_gia_partito_non_si_rimette_in_fila(self):
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main)\n",
                    "a-1: finito x ✅ approvato dopo 1 cicli (sessione 'S1')\na-2: avviato 2026-01-02\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), [])

    def test_bozza_non_si_sblocca(self):
        (self.cartella / "a").mkdir()
        (self.cartella / "a" / "2.txt").write_text("PARTE TECNICA: da completare con il blocco SEARCH", encoding="utf-8")
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main)\n",
                    "a-1: finito x ✅ approvato dopo 1 cicli (sessione 'S1')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), [])
        (self.cartella / "a" / "2.txt").write_text("ordine finito, con SEARCH esatti", encoding="utf-8")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG), ["a/2.txt"])

    def test_prova_non_scrive(self):
        self.scrivi("a/1.txt\n# a/2.txt (IN ATTESA: dopo a/1 in main)\n",
                    "a-1: finito x ✅ approvato dopo 1 cicli (sessione 'S1')\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, LOG, prova=True), ["a/2.txt"])
        self.assertTrue(self.fila()[1].startswith("# a/2.txt"))

    def test_stato_e_richiesta(self):
        (self.cartella / sblocca_attese.RICHIESTA).write_text("x", encoding="utf-8")
        riga = sblocca_attese.scrivi_stato(self.runs, ["a/2.txt"])
        self.assertIn("sbloccati: a/2.txt", riga)
        self.assertFalse((self.cartella / sblocca_attese.RICHIESTA).exists())
        self.assertEqual(sblocca_attese.ultimo_esito(self.runs / "vuota"), "")
        self.assertIn("sbloccati", (self.cartella / sblocca_attese.STATO).read_text(encoding="utf-8"))

    def test_chiedi_sblocco_scrive_la_richiesta(self):
        radice = self.runs / "r"
        sblocca_attese.chiedi_sblocco(radice)
        self.assertTrue((radice / "runs" / "cotti-ordini" / sblocca_attese.RICHIESTA).is_file())


if __name__ == "__main__":
    unittest.main()
