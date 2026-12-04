"""Test per tools/sonar_gate_main.py (solo logica pura, senza rete)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.sonar_gate_main import motivo_blocco  # noqa: E402


class TestSonarGateMain(unittest.TestCase):
    def test_pulito_restituisce_none(self):
        self.assertIsNone(motivo_blocco("OK", 0, 0))

    def test_quality_gate_non_verde(self):
        msg = motivo_blocco("ERROR", 0, 0)
        self.assertIsNotNone(msg)
        self.assertIn("Quality Gate", msg)

    def test_vulnerabilita_aperte(self):
        msg = motivo_blocco("OK", 2, 0)
        self.assertIsNotNone(msg)
        self.assertIn("2 vulnerabilità", msg)

    def test_segnalazioni_bloccanti_aperte(self):
        msg = motivo_blocco("OK", 0, 3)
        self.assertIsNotNone(msg)
        self.assertIn("3 segnalazioni bloccanti", msg)


if __name__ == "__main__":
    unittest.main()
