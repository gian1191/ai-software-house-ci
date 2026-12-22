import unittest

from tools import rami_locali


def ramo(tema, commit=1, modifiche=0, conflitto=False, cartella=True, casa=True):
    return {"tema": tema, "commit": commit, "modifiche": modifiche, "conflitto": conflitto, "cartella": cartella,
            "casa": casa}


class TestRamiLocali(unittest.TestCase):
    def test_tema_da_ramo(self):
        self.assertEqual(rami_locali.tema_da_ramo("ai/pr-207"), "pr-207")
        self.assertEqual(rami_locali.tema_da_ramo("ai-house/x"), "")
        self.assertEqual(rami_locali.tema_da_ramo("main"), "")

    def test_pronto_se_ha_lavoro_e_niente_ostacoli(self):
        self.assertEqual(rami_locali.pubblicabili([ramo("a")]), ["a"])

    def test_scartati_gli_ostacoli(self):
        rami = [
            ramo("senza-lavoro", commit=0),
            ramo("modificato", modifiche=2),
            ramo("conflitto", conflitto=True),
            ramo("senza-cartella", cartella=False),
            ramo("di-una-sessione", casa=False),
            ramo("buono"),
        ]
        self.assertEqual(rami_locali.pubblicabili(rami), ["buono"])


if __name__ == "__main__":
    unittest.main()
