"""Test per la logica di scadenza dello stop in tools/unioni_automatiche.sh."""

import unittest
from pathlib import Path


class UnioniStopScadeTest(unittest.TestCase):
    def test_script_contiene_elementi_richiesti(self):
        script_path = Path("tools/unioni_automatiche.sh")
        self.assertTrue(script_path.exists(), "tools/unioni_automatiche.sh deve esistere")

        testo = script_path.read_text(encoding="utf-8")

        # Verifica presenza delle stringhe chiave
        self.assertIn("stop-tentativi.txt", testo, "Deve contenere 'stop-tentativi.txt'")
        self.assertIn("unioni-stato.txt", testo, "Deve contenere 'unioni-stato.txt'")
        self.assertIn("-ge 3600", testo, "Deve contenere '-ge 3600'")


if __name__ == "__main__":
    unittest.main()
