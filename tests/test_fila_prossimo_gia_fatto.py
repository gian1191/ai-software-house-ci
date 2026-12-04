import unittest

from tools import fila_prossimo


class FilaProssimoGiaFattoTest(unittest.TestCase):
    def test_salta_ordine_gia_fatto(self):
        fila = ["a.txt", "b.txt"]
        self.assertEqual(fila_prossimo.prossimo(fila, [], gia_fatto=lambda r: r == "a.txt"), "b.txt")

    def test_senza_controllo_come_prima(self):
        self.assertEqual(fila_prossimo.prossimo(["a.txt"], []), "a.txt")


if __name__ == "__main__":
    unittest.main()
