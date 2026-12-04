import unittest
from pathlib import Path

class TestSimulatoreOminoHtml(unittest.TestCase):
    def test_desk_iphone_exists_once_and_order(self):
        html_path = Path("templates/office/index.html")
        self.assertTrue(html_path.exists(), "templates/office/index.html non trovato")
        
        content = html_path.read_text(encoding="utf-8")
        
        # Controlla che desk-iphone compaia una sola volta
        count_iphone = content.count('id="desk-iphone"')
        self.assertEqual(count_iphone, 1, f"desk-iphone deve comparire una sola volta, trovato {count_iphone} volte")
        
        # Trova le posizioni
        idx_hacker = content.find('id="desk-hacker"')
        idx_iphone = content.find('id="desk-iphone"')
        idx_qa = content.find('id="desk-qa"')
        
        # Controlla che desk-hacker e desk-qa esistano
        self.assertNotEqual(idx_hacker, -1, "desk-hacker non trovato")
        self.assertNotEqual(idx_qa, -1, "desk-qa non trovato")
        self.assertNotEqual(idx_iphone, -1, "desk-iphone non trovato")
        
        # Controlla che desk-iphone stia dopo desk-hacker
        self.assertGreater(idx_iphone, idx_hacker, "desk-iphone deve stare dopo desk-hacker nel file")

if __name__ == "__main__":
    unittest.main()
