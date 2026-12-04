import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")


class TestSchedeTraduttore(unittest.TestCase):
    def test_compito_nelle_tessere_e_in_testata(self):
        self.assertIn('Traduttore.metti(el.querySelector(".tile-task"), s.task || "");', JS)
        self.assertIn('Traduttore.metti($("task"), s.task || "");', JS)

    def test_titolo_dei_passi_degli_ordini(self):
        self.assertIn("Traduttore.metti(head, st.title, `${n + 1}. `);", JS)

    def test_dettaglio_con_originale_consultabile(self):
        self.assertIn("Traduttore.tr(ev.text)", JS)
        self.assertIn('<details class="orig"><summary>Mostra originale</summary>', JS)

    def test_pulsante_collegato(self):
        self.assertIn('$("traduttore").addEventListener("click"', JS)
        self.assertIn("Traduttore.ridisegna();", JS)


if __name__ == "__main__":
    unittest.main()
