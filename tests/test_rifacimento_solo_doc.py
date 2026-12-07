import re
import unittest
from unittest import mock

from tools import doc_obbligatoria
from tools import handover_documentazione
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

    def test_frase_intera_senza_punto_finale(self):
        for cambiati in (["tools/x.py"], ["tools/x.py", "docs/guida/a.md"], ["tools/x.py", "docs/architettura/a.md"]):
            frase = doc_obbligatoria.manca_documentazione(cambiati)[0].rstrip(".")
            self.assertTrue(r.solo_documentazione(frase), frase)
            self.assertFalse(r.solo_documentazione(f"{frase} Test rossi"), frase)

    def test_due_pagine_nella_stessa_frase_naturale(self):
        for motivo in ("manca la documentazione e la guida", "Manca la guida e la documentazione tecnica.",
                       "manca la documentazione tecnica e la guida", "manca la guida e la documentazione"):
            self.assertTrue(r.solo_documentazione(motivo), motivo)
        for motivo in ("manca la documentazione e la guida e i test", "manca la documentazione e la guida di test"):
            self.assertFalse(r.solo_documentazione(motivo), motivo)

    def test_due_frasi_attaccate_senza_separatore_danno_falso(self):
        for motivo in ("manca la guidamanca la documentazione", "manca la documentazionemanca la guida",
                       "documentazione mancantemanca la guida"):
            self.assertFalse(r.solo_documentazione(motivo), motivo)
        self.assertTrue(r.solo_documentazione("manca la guida. manca la documentazione"))
        self.assertTrue(r.solo_documentazione("manca la guida manca la documentazione"))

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

    def test_un_nome_con_le_maiuscole_resta_identico_nella_riga_quando_e_fatto(self):
        finto = (("la guida in parole semplici", "docs/guida/PR-{numero}-Novita.md", "una guida."),)
        with mock.patch.object(handover_documentazione, "DOCUMENTI", finto):
            testo = r.ordine_doc(7, ["tools/x.py", "docs/architettura/x.md"])
        riga = next(r_ for r_ in testo.splitlines() if r_.startswith("QUANDO È FATTO"))
        self.assertIn("docs/guida/PR-7-Novita.md", riga)
        self.assertTrue(riga.split(": ", 1)[1].startswith("Esiste "))

    def test_la_riga_dei_file_dice_se_sono_cambiati_o_solo_nominati(self):
        cambiati = r.ordine_doc(7, ["tools/x.py"])
        nominati = r.ordine_doc(7, ["tools/x.py"], nominati=True)
        self.assertIn("File di codice cambiati dalla PR (solo da leggere, non toccarli):", cambiati)
        self.assertNotIn("nominati nell'ordine di partenza", cambiati)
        self.assertIn("File di codice nominati nell'ordine di partenza (solo da leggere, non toccarli):", nominati)
        self.assertNotIn("cambiati dalla PR", nominati)

    def test_nome_ordine(self):
        self.assertEqual(r.nome_ordine(779), "documenta-pr-779.txt")


if __name__ == "__main__":
    unittest.main()
