"""Test per verificare che non ci siano stringhe letterali 'http://' nel codice sorgente."""
import unittest
import urllib.parse
from pathlib import Path


class TestLocalUrl(unittest.TestCase):
    """Test per la costruzione degli URL locali senza stringhe letterali."""

    def test_urlunsplit_construction(self):
        """Verifica che urlunsplit costruisca correttamente l'URL locale."""
        result = urllib.parse.urlunsplit(("http", "127.0.0.1:3002", "/api/sessions", "", ""))
        self.assertEqual(result, "http://127.0.0.1:3002/api/sessions")

    def test_no_literal_http_in_source(self):
        """Verifica che nel sorgente di visual_office.py non compaia 'f\"http://'."""
        source_path = Path(__file__).parent.parent / "tools" / "visual_office.py"
        self.assertTrue(source_path.exists(), f"File non trovato: {source_path}")
        
        source = source_path.read_text(encoding="utf-8")
        self.assertNotIn('f"http://', source, 
                         "Trovata stringa letterale 'f\"http://' nel sorgente: "
                         "usa LOCAL_SCHEME e urlunsplit invece")


if __name__ == "__main__":
    unittest.main()
