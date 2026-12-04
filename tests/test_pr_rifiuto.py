import unittest

from tools import pr_rifiuto


class MotivoRifiutoTest(unittest.TestCase):
    def test_pr_normale_va_bene(self):
        self.assertIsNone(pr_rifiuto.motivo_rifiuto("fila/1 · sessione 20261116 · Aggiunge il tetto", "Corpo"))

    def test_titolo_vuoto_o_mancante(self):
        self.assertEqual(pr_rifiuto.motivo_rifiuto("", "Corpo"), "titolo vuoto")
        self.assertEqual(pr_rifiuto.motivo_rifiuto(None, "Corpo"), "titolo vuoto")

    def test_titolo_tagliato_a_meta(self):
        self.assertEqual(pr_rifiuto.motivo_rifiuto("Sistema la fila (", "Corpo"), "titolo tagliato a metà")
        self.assertEqual(pr_rifiuto.motivo_rifiuto("Sistema la fila:", "Corpo"), "titolo tagliato a metà")

    def test_prefisso_non_ammesso(self):
        self.assertEqual(pr_rifiuto.motivo_rifiuto("SPIEGAZIONE SEMPLICE: tetto", "Corpo"),
                         "titolo con un prefisso non ammesso")

    def test_titolo_troppo_lungo(self):
        self.assertIn("più lungo", pr_rifiuto.motivo_rifiuto("a" * 121, "Corpo"))

    def test_corpo_vuoto(self):
        self.assertEqual(pr_rifiuto.motivo_rifiuto("Titolo", "   "), "corpo vuoto")
        self.assertEqual(pr_rifiuto.motivo_rifiuto("Titolo", None), "corpo vuoto")


if __name__ == "__main__":
    unittest.main()
