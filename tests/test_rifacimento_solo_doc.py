import re
import unittest

from tools import doc_obbligatoria
from tools import rifacimento_solo_doc as r


class SoloDocumentazioneTest(unittest.TestCase):
    def test_manca_solo_la_documentazione(self):
        for motivo in ("manca la documentazione", "Manca la documentazione.", "  manca la documentazione  ",
                       "manca la documentazione tecnica e manca la guida"):
            self.assertTrue(r.solo_documentazione(motivo), motivo)

    def test_frasi_note(self):
        for motivo in ("Manca la documentazione; manca la guida", "documentazione mancante",
                       "MANCA   LA   GUIDA", "manca la documentazione tecnica"):
            self.assertTrue(r.solo_documentazione(motivo), motivo)

    def test_frase_intera_di_doc_obbligatoria(self):
        for cambiati in (["tools/x.py"], ["tools/x.py", "docs/guida/a.md"], ["tools/x.py", "docs/architettura/a.md"]):
            frase = doc_obbligatoria.manca_documentazione(cambiati)[0]
            self.assertTrue(r.solo_documentazione(frase), frase)
            self.assertTrue(r.solo_documentazione(f"{frase}; manca la guida"), frase)
            self.assertFalse(r.solo_documentazione(f"{frase} Test rossi."), frase)

    def test_la_parola_documentazione_da_sola_non_basta(self):
        for motivo in ("senza documentazione di test", "documentazione e test rossi", "documentazione",
                       "manca la documentazione di test", "manca la documentazione tecnica e la documentazione guida",
                       "Il codice è cambiato ma manca la documentazione e i test sono rossi"):
            self.assertFalse(r.solo_documentazione(motivo), motivo)

    def test_altri_motivi_non_sono_solo_documentazione(self):
        for motivo in ("test rossi", "", "   ", "manca la documentazione e i test rossi",
                       "test rossi; manca la documentazione", "non approvato"):
            self.assertFalse(r.solo_documentazione(motivo), motivo)

    def test_motivo_non_testo_vale_falso(self):
        self.assertFalse(r.solo_documentazione(None))


class OrdineDocTest(unittest.TestCase):
    def setUp(self):
        self.testo = r.ordine_doc(779, ["tools/load_guard.py", "tests/test_load_guard.py"])

    def percorsi(self, testo):
        return set(re.findall(r"\b[\w./-]+\.(?:py|md|txt|sh|json|js)\b", testo))

    def test_senza_documenti_chiede_tutte_e_due_le_pagine(self):
        self.assertEqual(self.percorsi(self.testo) - {"tools/load_guard.py", "tests/test_load_guard.py"},
                         {"docs/guida/pr-779-novita.md", "docs/architettura/pr-779-novita.md"})

    def test_con_la_pagina_tecnica_chiede_solo_la_guida(self):
        testo = r.ordine_doc(779, ["tools/load_guard.py", "docs/architettura/load-guard.md"])
        self.assertIn("docs/guida/pr-779-novita.md", testo)
        self.assertNotIn("docs/architettura/pr-779-novita.md", testo)

    def test_con_la_guida_chiede_solo_la_pagina_tecnica(self):
        testo = r.ordine_doc(779, ["tools/load_guard.py", "docs/guida/load-guard.md"])
        self.assertIn("docs/architettura/pr-779-novita.md", testo)
        self.assertNotIn("docs/guida/pr-779-novita.md", testo)

    def test_se_non_si_sa_cosa_manca_chiede_tutte_e_due_le_pagine(self):
        testo = r.ordine_doc(779, [])
        self.assertIn("docs/guida/pr-779-novita.md", testo)
        self.assertIn("docs/architettura/pr-779-novita.md", testo)
        self.assertIn("- (nessun file di codice)", testo)

    def test_e_un_ordine_piccolo_che_non_tocca_il_codice(self):
        self.assertIn("SCOPO:", self.testo)
        self.assertIn("Non modificare altri file", self.testo)
        self.assertIn("non toccarli", self.testo)

    def test_i_file_cambiati_sono_solo_contesto(self):
        self.assertIn("- tools/load_guard.py", self.testo)
        self.assertNotIn("- tests/test_load_guard.py", self.testo)  # le prove non sono codice da spiegare

    def test_nome_ordine(self):
        self.assertEqual(r.nome_ordine(779), "documenta-pr-779.txt")


if __name__ == "__main__":
    unittest.main()
