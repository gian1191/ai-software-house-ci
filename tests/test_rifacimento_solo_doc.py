import re
import unittest

from tools import rifacimento_solo_doc as r


class SoloDocumentazioneTest(unittest.TestCase):
    def test_manca_solo_la_documentazione(self):
        for motivo in ("manca la documentazione", "Manca la documentazione.", "  manca la documentazione  ",
                       "manca la documentazione tecnica e la documentazione guida"):
            self.assertTrue(r.solo_documentazione(motivo), motivo)

    def test_altri_motivi_non_sono_solo_documentazione(self):
        for motivo in ("test rossi", "", "   ", "manca la documentazione e i test rossi",
                       "test rossi; manca la documentazione", "non approvato"):
            self.assertFalse(r.solo_documentazione(motivo), motivo)

    def test_motivo_non_testo_vale_falso(self):
        self.assertFalse(r.solo_documentazione(None))


class OrdineDocTest(unittest.TestCase):
    def setUp(self):
        self.testo = r.ordine_doc(779, ["tools/load_guard.py", "tests/test_load_guard.py"])

    def test_cita_un_solo_file_e_sta_in_docs(self):
        percorsi = set(re.findall(r"\b[\w./-]+\.(?:py|md|txt|sh|json|js)\b", self.testo))
        self.assertEqual(percorsi - {"tools/load_guard.py", "tests/test_load_guard.py"}, {"docs/guida/pr-779-novita.md"})

    def test_chiede_solo_la_guida_nuova_e_dice_di_non_toccare_il_codice(self):
        self.assertIn("SCOPO:", self.testo)
        self.assertIn("docs/guida/pr-779-novita.md", self.testo)
        self.assertIn("Non modificare altri file", self.testo)
        self.assertNotIn("docs/architettura", self.testo)

    def test_i_file_cambiati_sono_solo_contesto(self):
        self.assertIn("- tools/load_guard.py", self.testo)
        self.assertNotIn("- tests/test_load_guard.py", self.testo)  # le prove non sono codice da spiegare

    def test_nome_ordine(self):
        self.assertEqual(r.nome_ordine(779), "documenta-pr-779.txt")


if __name__ == "__main__":
    unittest.main()
