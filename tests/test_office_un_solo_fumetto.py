"""Nell'ufficio c'è un solo fumetto: l'ultimo messaggio dell'ultimo agente, anche sul telefono."""

import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
CSS = (OFFICE / "office.css").read_text(encoding="utf-8")


class TestUnSoloFumetto(unittest.TestCase):
    def test_say_nasconde_i_fumetti_degli_altri(self):
        body = JS.split("function say(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("if (other !== a) hush(other)", body)

    def test_consegna_non_nasconde_ne_sovrascrive(self):
        h = re.search(r"function handoff\(.*?\n}\n", JS, re.S).group(0)
        self.assertNotIn("hush(a)", h)
        self.assertNotIn("say(", h)

    def test_niente_attenuazione(self):
        self.assertNotIn("dim", JS.split("function say(", 1)[0][-3000:].replace("handoff", ""))
        self.assertNotIn(".bubble.show.dim", CSS)

    def test_visibile_sul_telefono(self):
        phone = CSS.split("@media (max-width: 760px)", 1)[1].split("\n}\n", 1)[0]
        self.assertNotRegex(phone, r"\.bubble \{ display: none")
        self.assertIn(".bubble {", phone)


if __name__ == "__main__":
    unittest.main()
