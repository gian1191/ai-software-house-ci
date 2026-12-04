import unittest

from tools import rotazione_modello_dev as r


class RotazioneModelloDevTest(unittest.TestCase):
    def test_il_primo_va_in_fondo(self):
        self.assertEqual(r.catena_ruotata(["a", "b", "c"]), ["b", "c", "a"])

    def test_due_passi(self):
        self.assertEqual(r.catena_ruotata(["a", "b", "c"], 2), ["c", "a", "b"])

    def test_passi_oltre_la_lunghezza(self):
        self.assertEqual(r.catena_ruotata(["a", "b", "c"], 4), ["b", "c", "a"])

    def test_un_solo_modello_o_nessuno_non_cambia(self):
        self.assertEqual(r.catena_ruotata(["a"]), ["a"])
        self.assertEqual(r.catena_ruotata([]), [])
        self.assertEqual(r.catena_ruotata(None), [])

    def test_zero_passi_non_cambia(self):
        self.assertEqual(r.catena_ruotata(["a", "b"], 0), ["a", "b"])

    def test_non_modifica_l_originale(self):
        originale = ["a", "b", "c"]
        r.catena_ruotata(originale)
        self.assertEqual(originale, ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
