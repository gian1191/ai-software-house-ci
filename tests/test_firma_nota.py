import unittest

from tools import firma_nota


def _eventi(n):
    return [{"phase": "error", "text": "SEARCH non corrisponde al codice"} for _ in range(n)]


class FirmaNotaTest(unittest.TestCase):
    def test_approvate_non_segnate(self):
        for n in (0, 2, 5):
            self.assertEqual(firma_nota.nota(_eventi(n)), "")

    def test_bocciate_segnate(self):
        self.assertEqual(firma_nota.nota(iter(_eventi(10))), "FIRMA-SEARCH 10")

    def test_session_start_ignorata(self):
        eventi = _eventi(5) + [{"phase": "session_start", "text": "SEARCH non corrisponde"}]
        self.assertEqual(firma_nota.nota(eventi), "")

    def test_firme_solo_righe_finite(self):
        righe = ["a: avviato ieri", "a: finito ieri non approvato FIRMA-SEARCH 8",
                 "b: finito oggi approvato"]
        self.assertEqual(firma_nota.firme_ultimi_ordini(righe), [True, False])

    def test_da_spezzare_guarda_ultima_riga(self):
        righe = ["a: finito x FIRMA-SEARCH 8", "b: finito x FIRMA-SEARCH 9",
                 "b: spezzato in 3 ordini", "c: SALTATO x FIRMA-SEARCH"]
        self.assertEqual(firma_nota.da_spezzare(righe), ["a", "c"])


if __name__ == "__main__":
    unittest.main()
