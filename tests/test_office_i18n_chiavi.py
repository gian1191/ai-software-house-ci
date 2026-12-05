import unittest

from tools.office_i18n_chiavi import aggiungi_chiavi

ITALIANO = {"attive": "Attive", "segui": "Segui", "cerca": "Cerca"}


class TestChiavi(unittest.TestCase):
    def test_elemento_con_solo_testo(self):
        self.assertEqual(aggiungi_chiavi("<button>Attive</button>", ITALIANO),
                         '<button data-i18n="attive">Attive</button>')

    def test_testo_accanto_ad_altri_elementi(self):
        self.assertEqual(aggiungi_chiavi("<label><input> Segui</label>", ITALIANO),
                         '<label><input> <span data-i18n="segui">Segui</span></label>')

    def test_attributi(self):
        pagina = aggiungi_chiavi('<input placeholder="Cerca" aria-label="Cerca">', ITALIANO)
        self.assertIn('data-i18n-placeholder="cerca"', pagina)
        self.assertIn('data-i18n-aria-label="cerca"', pagina)

    def test_ripetuta_non_cambia(self):
        una = aggiungi_chiavi('<p>Attive</p><label><input> Segui</label><img alt="Cerca"/>', ITALIANO)
        self.assertEqual(aggiungi_chiavi(una, ITALIANO), una)

    def test_testo_sconosciuto_intatto(self):
        self.assertEqual(aggiungi_chiavi("<p>Altro</p>", ITALIANO), "<p>Altro</p>")


if __name__ == "__main__":
    unittest.main()
