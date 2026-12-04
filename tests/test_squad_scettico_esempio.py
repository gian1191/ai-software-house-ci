"""Allo scettico si mostra un esempio completo del formato giusto."""

import json
import re
import unittest

from tools.squad import SKEPTIC_PROMPT


class TestScetticoEsempio(unittest.TestCase):
    def test_il_prompt_contiene_un_esempio_che_e_json_valido(self):
        inizio = SKEPTIC_PROMPT.index("Esempio completo: ") + len("Esempio completo: ")
        esempio = json.loads(SKEPTIC_PROMPT[inizio:])
        self.assertIsInstance(esempio["problemi"], list)
        self.assertIsInstance(esempio["gravi"], bool)
        self.assertEqual(set(esempio["problemi"][0]), {"sotto_domanda", "tipo", "dettaglio"})

    def test_il_prompt_ricorda_le_regole(self):
        for parola in ("true o false", "lista vuota", "virgolette doppie"):
            self.assertIn(parola, SKEPTIC_PROMPT)


if __name__ == "__main__":
    unittest.main()
