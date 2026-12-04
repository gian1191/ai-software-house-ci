import unittest
from pathlib import Path


class TestOfficeApiUrl(unittest.TestCase):
    def setUp(self):
        self.js_path = Path("templates/office/office.js")
        self.content = self.js_path.read_text(encoding="utf-8")

    def test_api_url_function_exists(self):
        """Verifica che la funzione apiUrl sia presente nel file."""
        self.assertIn("function apiUrl", self.content)

    def test_no_old_fetch_state_pattern(self):
        """Verifica che non compaia più il vecchio pattern fetch(`/api/state${."""
        self.assertNotIn("fetch(`/api/state${", self.content)

    def test_no_old_fetch_orders_pattern(self):
        """Verifica che non compaia più il vecchio pattern fetch(`/api/orders?session=${."""
        self.assertNotIn("fetch(`/api/orders?session=${", self.content)


if __name__ == "__main__":
    unittest.main()
