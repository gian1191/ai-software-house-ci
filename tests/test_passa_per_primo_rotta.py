import unittest
from pathlib import Path


class TestPassaPerPrimoRotta(unittest.TestCase):
    def test_rotta_senza_sessione(self):
        contenuto = Path("tools/visual_office.py").read_text(encoding="utf-8")
        self.assertIn('if path == "/api/fila/in-testa":', contenuto)
        self.assertNotIn('"/api/fila/in-testa" and session', contenuto)


if __name__ == "__main__":
    unittest.main()
