import tempfile
import unittest
from pathlib import Path

from tools import fila_casa


class TestMettiInTesta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        (self.runs / "cotti-ordini").mkdir()
        self.fila = self.runs / "cotti-ordini" / "fila.txt"
        self.fila.write_text("# commento\na.txt\nb.txt\nc.txt\n", encoding="utf-8")

    def righe(self):
        return self.fila.read_text(encoding="utf-8").splitlines()

    def test_porta_l_ordine_in_cima_senza_toccare_il_commento(self):
        self.assertTrue(fila_casa.metti_in_testa(self.runs, "c.txt"))
        self.assertEqual(self.righe(), ["# commento", "c.txt", "a.txt", "b.txt"])

    def test_se_e_gia_il_primo_non_cambia_niente(self):
        self.assertTrue(fila_casa.metti_in_testa(self.runs, "a.txt"))
        self.assertEqual(self.righe(), ["# commento", "a.txt", "b.txt", "c.txt"])

    def test_un_ordine_gia_partito_non_si_sposta(self):
        (self.runs / "cotti-ordini" / "fila-stato.txt").write_text("b: avviato 2026-11-04 10:00:00\n", encoding="utf-8")
        self.assertFalse(fila_casa.metti_in_testa(self.runs, "b.txt"))
        self.assertEqual(self.righe(), ["# commento", "a.txt", "b.txt", "c.txt"])

    def test_un_ordine_che_non_c_e(self):
        self.assertFalse(fila_casa.metti_in_testa(self.runs, "x.txt"))

    def test_senza_fila(self):
        self.fila.unlink()
        self.assertFalse(fila_casa.metti_in_testa(self.runs, "a.txt"))


if __name__ == "__main__":
    unittest.main()
