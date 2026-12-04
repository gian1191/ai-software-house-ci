import unittest
from pathlib import Path


class TestSimulatoreOminoJS(unittest.TestCase):
    """Test per verificare l'aggiunta di Simulatore_iPhone in office.js."""

    def setUp(self):
        """Carica il contenuto di office.js."""
        self.office_js_path = (
            Path(__file__).resolve().parents[1]
            / "templates"
            / "office"
            / "office.js"
        )
        self.content = self.office_js_path.read_text(encoding="utf-8")

    def test_node_avatar_contains_simulatore_iphone(self):
        """Verifica che NODE_AVATAR contenga Simulatore_iPhone: 'iphone'."""
        self.assertIn('Simulatore_iPhone: "iphone"', self.content)

    def test_main_node_contains_iphone_simulatore(self):
        """Verifica che MAIN_NODE contenga iphone: 'Simulatore_iPhone'."""
        self.assertIn('iphone: "Simulatore_iPhone"', self.content)

    def test_pentest_agent_unchanged_in_node_avatar(self):
        """Verifica che Pentest_Agent: 'hacker' rimanga invariato in NODE_AVATAR."""
        self.assertIn('Pentest_Agent: "hacker"', self.content)

    def test_qa_agent_unchanged_in_node_avatar(self):
        """Verifica che QA_Agent: 'qa' rimanga invariato in NODE_AVATAR."""
        self.assertIn('QA_Agent: "qa"', self.content)

    def test_hacker_unchanged_in_main_node(self):
        """Verifica che hacker: 'Pentest_Agent' rimanga invariato in MAIN_NODE."""
        self.assertIn('hacker: "Pentest_Agent"', self.content)


if __name__ == "__main__":
    unittest.main()
