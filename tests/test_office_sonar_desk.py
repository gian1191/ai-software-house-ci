"""La stanza Test ha una scrivania separata e un omino per Sonar_Agent."""
import re
import unittest
from pathlib import Path

from tools import visual_office

OFFICE = Path("templates/office")


class TestOfficeSonarDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (OFFICE / "office.js").read_text(encoding="utf-8")
        cls.html = (OFFICE / "index.html").read_text(encoding="utf-8")
        cls.css = (OFFICE / "office.css").read_text(encoding="utf-8")

    def test_desk_is_in_html_and_css(self):
        self.assertIn('id="desk-sonar"', self.html)
        self.assertIn("#desk-sonar { --accent", self.css)
        self.assertIn("#desk-sonar { left:", self.css)

    def test_desks_in_test_room_do_not_overlap(self):
        def span(name):
            m = re.search(rf'class="desk small" id="{name}" style="left:([\d.]+)%', self.html)
            return float(m.group(1)) - 3.5, float(m.group(1)) + 3.5
        a, b = span("desk-test"), span("desk-sonar")
        self.assertLessEqual(a[1], b[0])
        self.assertGreaterEqual(a[0], 45)
        self.assertLessEqual(b[1], 63)

    def test_sonar_role_and_nodes(self):
        self.assertRegex(self.js, r'sonar: \{ name: "Sonar".*\n.*desk: "desk-sonar"')
        self.assertIn('Sonar_Agent: "sonar"', self.js)
        self.assertIn('Rilascio_Git: "dev"', self.js)
        self.assertIn('Sonar_Agent: "Sonar"', self.js)
        self.assertRegex(self.js, r"sonar: \{ home: \[38, 60\]")

    def test_server_sends_sonar_avatar(self):
        self.assertEqual(visual_office.AVATAR_OF["Sonar_Agent"], "sonar")
        self.assertEqual(visual_office.AVATAR_OF["Rilascio_Git"], "dev")


if __name__ == "__main__":
    unittest.main()
