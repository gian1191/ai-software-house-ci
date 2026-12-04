import unittest
from pathlib import Path


class TestOfficeAttiveSenzaErrore(unittest.TestCase):
    """Test che verifica la rimozione di 'errore' dalle sessioni attive in office.js."""

    def test_isActive_senza_errore(self):
        # Percorso del file office.js rispetto a questo test
        office_js_path = Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js"

        self.assertTrue(office_js_path.exists(), f"File non trovato: {office_js_path}")

        content = office_js_path.read_text(encoding="utf-8")

        # Trova la riga che inizia con "const isActive"
        is_active_line = None
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("const isActive"):
                is_active_line = stripped
                break

        # Verifiche
        self.assertIsNotNone(is_active_line, "La riga 'const isActive' non è stata trovata")
        self.assertIn("in corso", is_active_line, "La riga deve contenere 'in corso'")
        self.assertIn("rilanciata", is_active_line, "La riga deve contenere 'rilanciata'")
        self.assertNotIn("ferma?", is_active_line, "La riga NON deve contenere 'ferma?'")
        self.assertNotIn("errore", is_active_line, "La riga NON deve contenere 'errore'")


if __name__ == "__main__":
    unittest.main()
