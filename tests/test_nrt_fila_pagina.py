import unittest

from tools import nrt_fila_pagina as pagina


class TestNrtFilaPagina(unittest.TestCase):
    def test_indice_ha_filtro_e_script(self):
        self.assertEqual(pagina.problemi_indice(pagina.leggi("index.html")), [])

    def test_indice_vuoto_segnala_due_mancanze(self):
        self.assertEqual(len(pagina.problemi_indice("<html></html>")), 2)

    def test_pulsante_solo_per_ordini_in_coda(self):
        self.assertEqual(pagina.problemi_pulsante(pagina.leggi("fila_casa.js")), [])

    def test_pulsante_fuori_dal_blocco_viene_segnalato(self):
        script = pagina.CONDIZIONE + " } " + pagina.PULSANTE
        self.assertEqual(len(pagina.problemi_pulsante(script)), 1)

    def test_pulsante_assente_viene_segnalato(self):
        self.assertEqual(len(pagina.problemi_pulsante("")), 1)

    def test_blocco_mancante_o_non_chiuso_e_vuoto(self):
        self.assertEqual(pagina.blocco_in_coda(""), "")
        self.assertEqual(pagina.blocco_in_coda(pagina.CONDIZIONE), "")
        self.assertEqual(pagina.blocco_in_coda(pagina.CONDIZIONE + " x"), "")


if __name__ == "__main__":
    unittest.main()
