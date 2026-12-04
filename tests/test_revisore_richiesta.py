"""Test per verificare che il system prompt del Revisore includa la richiesta originale e i controlli automatici."""
import unittest
from tools.revisore_testo import messaggi


class TestRevisoreRichiesta(unittest.TestCase):
    def test_system_prompt_contiene_richiesta_originale_e_controlli_automatici(self):
        msgs = messaggi("prova", "diff", "nessun problema")
        system_content = msgs[0]["content"]
        self.assertIn("richiesta originale", system_content)
        self.assertIn("controlli automatici", system_content)


if __name__ == "__main__":
    unittest.main()
