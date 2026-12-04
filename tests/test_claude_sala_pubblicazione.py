import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.js").read_text(encoding="utf-8")


class TestClaudeSalaPubblicazione(unittest.TestCase):
    def test_la_scheda_mostra_la_pubblicazione_in_main(self):
        self.assertIn("Pubblicazione in main", JS)
        self.assertIn("/api/pubblicazione", JS)

    def test_dice_chi_sta_pubblicando_e_cosa_e_in_coda(self):
        self.assertIn("Sta pubblicando:", JS)
        self.assertIn("Nessuno sta pubblicando in questo momento.", JS)
        self.assertIn("in coda", JS)

    def test_mostra_le_pr_aperte_di_claude_e_della_casa(self):
        self.assertIn("PR aperte su GitHub", JS)
        self.assertIn("p.pr_aperte", JS)

    def test_si_aggiorna_con_la_scheda_aperta(self):
        # cerca la chiamata a pubblicazione() dentro la funzione carica
        dopo_carca = JS.split("async function carica()", 1)[1]
        # prendi un tratto sufficiente (fino a 500 caratteri) per includere la chiamata
        tratto = dopo_carca[:500]
        self.assertIn("pubblicazione()", tratto)


if __name__ == "__main__":
    unittest.main()
