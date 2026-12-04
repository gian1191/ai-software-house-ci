import unittest
import os

class TestClaudeFiltro(unittest.TestCase):
    def test_office_js_contains_filter_elements(self):
        file_path = os.path.join(os.path.dirname(__file__), '..', 'templates', 'office', 'office.js')
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        self.assertIn('claude-filter', content)
        self.assertIn('let claudeFilter', content)
        self.assertIn('rank[a.stato]', content)

if __name__ == '__main__':
    unittest.main()
