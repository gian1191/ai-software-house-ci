import unittest

from tools.ordine_da_eseguire import da_eseguire, tentativi_veri

NON_PRONTI = "x: finito 2026-11-24 22:00:32 ❌ Servizi non pronti: sistemali e rilancia."


class OrdineDaEseguireServiziTest(unittest.TestCase):
    def test_servizi_non_pronti_non_contano(self):
        righe = ["x: avviato a", NON_PRONTI, "x: avviato b", NON_PRONTI]
        self.assertEqual(tentativi_veri(righe), 0)
        self.assertTrue(da_eseguire("x", righe, 2))

    def test_bocciature_vere_contano_ancora(self):
        righe = ["x: avviato a", "x: finito a ❌ non approvato", "x: avviato b", "x: finito b ❌ non approvato"]
        self.assertEqual(tentativi_veri(righe), 2)
        self.assertFalse(da_eseguire("x", righe, 2))

    def test_misto_un_tentativo_vero(self):
        righe = ["x: avviato a", NON_PRONTI, "x: avviato b", "x: finito b ⚠️ non approvato"]
        self.assertEqual(tentativi_veri(righe), 1)
        self.assertTrue(da_eseguire("x", righe))

    def test_i_non_pronti_di_prima_del_24_non_contano_piu(self):
        vecchio = "x: finito 2026-11-23 22:00:32 ❌ Servizi non pronti: sistemali e rilancia."
        righe = ["x: avviato a", vecchio, "x: avviato b", vecchio]
        self.assertEqual(tentativi_veri(righe), 0)
        self.assertTrue(da_eseguire("x", righe, 2))

    def test_avvio_senza_fine_conta(self):
        self.assertEqual(tentativi_veri(["x: avviato a"]), 1)


if __name__ == "__main__":
    unittest.main()
