import unittest

from tools import fila_precedenza, fila_prossimo


class FilaPrecedenzaTest(unittest.TestCase):
    def test_rifacimenti_davanti_nell_ordine_del_file(self):
        righe = ["a/1.txt", "rilavora-pr-9.txt", "# commento", "rilavora-pr-3-spezzato/1-x.txt"]
        self.assertEqual(fila_precedenza.rifacimenti_prima(righe),
                         ["rilavora-pr-9.txt", "rilavora-pr-3-spezzato/1-x.txt", "a/1.txt", "# commento"])

    def test_il_rifacimento_in_fondo_parte_per_primo(self):
        self.assertEqual(fila_prossimo.prossimo(["a/1.txt", "rilavora-pr-9.txt"], []), "rilavora-pr-9.txt")

    def test_rifacimento_gia_approvato_lascia_il_posto(self):
        stato = ["rilavora-pr-9: finito 2026-01-01 10:00:00 ✅ approvato"]
        self.assertEqual(fila_prossimo.prossimo(["a/1.txt", "rilavora-pr-9.txt"], stato), "a/1.txt")


if __name__ == "__main__":
    unittest.main()
