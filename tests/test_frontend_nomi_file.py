import unittest

from orchestrator import is_frontend_task


class TestFrontendNomiFile(unittest.TestCase):
    def test_il_nome_di_un_file_css_non_basta(self):
        self.assertFalse(is_frontend_task("Cambia una riga in templates/office/claude_sala.css e aggiungi un test"))

    def test_i_nomi_di_file_html_e_js_non_contano(self):
        self.assertFalse(is_frontend_task("Modifica index.html e office.js"))

    def test_una_vera_richiesta_di_interfaccia_resta(self):
        self.assertTrue(is_frontend_task("Crea una landing page per la pizzeria"))
        self.assertTrue(is_frontend_task("Costruisci un sito web con una dashboard"))

    def test_la_parola_css_da_sola_resta(self):
        self.assertTrue(is_frontend_task("Riscrivi il css con colori nuovi"))

    def test_testo_vuoto(self):
        self.assertFalse(is_frontend_task(""))
        self.assertFalse(is_frontend_task(None))


if __name__ == "__main__":
    unittest.main()
