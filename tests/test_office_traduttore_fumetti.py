import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")


class TestFumettiTraduttore(unittest.TestCase):
    def test_il_fumetto_traduce_il_testo(self):
        body = JS.split("function say(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("text = Traduttore.tr(text);", body)

    def test_la_scheda_ricorda_l_originale(self):
        body = JS.split("function setCard(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("Traduttore.metti(", body)

    def test_la_cronaca_ricorda_l_originale(self):
        body = JS.split("function addFeed(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("Traduttore.metti(text, ev.text);", body)


if __name__ == "__main__":
    unittest.main()
