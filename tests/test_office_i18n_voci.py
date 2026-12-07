import unittest

from tools.office_i18n_voci import VOCI


class VociTest(unittest.TestCase):
    def test_ci_sono_44_voci(self):
        self.assertEqual(len(VOCI), 44)

    def test_ogni_voce_ha_tre_testi_non_vuoti(self):
        for voce in VOCI:
            self.assertEqual(len(voce), 3)
            for testo in voce:
                self.assertIsInstance(testo, str)
                self.assertTrue(testo.strip())

    def test_chiavi_uniche(self):
        chiavi = [voce[0] for voce in VOCI]
        self.assertEqual(len(chiavi), len(set(chiavi)))

    def test_prima_e_ultima_voce(self):
        self.assertEqual(VOCI[0], ("titolo_pagina", "Ufficio Virtuale", "Virtual Office"))
        self.assertEqual(VOCI[-1], ("sistema", "Sistema", "System"))


if __name__ == "__main__":
    unittest.main()
