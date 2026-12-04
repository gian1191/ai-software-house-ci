"""Test di regressione per il fix del confronto float in load_guard.py (SonarCloud python:S1244)."""
import unittest
from pathlib import Path


class TestLoadGuardFloatComparison(unittest.TestCase):
    """Verifica che il confronto float pericoloso sia stato corretto."""

    def setUp(self) -> None:
        self.source_path = Path(__file__).parent.parent / "tools" / "load_guard.py"
        self.source_text = self.source_path.read_text(encoding="utf-8")

    def test_no_exact_float_equality_check(self) -> None:
        """Il file non deve contenere 'last_say == 0.0'."""
        self.assertNotIn(
            "last_say == 0.0",
            self.source_text,
            "Trovato confronto di uguaglianza esatta su float (last_say == 0.0). "
            "Usa <= 0.0 per evitare problemi di precisione floating-point."
        )

    def test_uses_safe_float_comparison(self) -> None:
        """Il file deve contenere 'last_say <= 0.0'."""
        self.assertIn(
            "last_say <= 0.0",
            self.source_text,
            "Manca il confronto sicuro 'last_say <= 0.0'. "
            "Verifica che la correzione sia stata applicata."
        )


if __name__ == "__main__":
    unittest.main()
