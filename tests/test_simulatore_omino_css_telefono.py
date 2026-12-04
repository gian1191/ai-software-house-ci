import unittest
from pathlib import Path


class TestSimulatoreOminoCSSTelefono(unittest.TestCase):
    def test_desk_iphone_and_hacker_rules_present(self):
        css_path = Path("templates/office/office.css")
        content = css_path.read_text(encoding="utf-8")

        self.assertIn("#desk-iphone { left: 55% !important; top: 30%; }", content)
        self.assertIn("#desk-hacker { left: 55% !important; top: 47%; }", content)


if __name__ == "__main__":
    unittest.main()
