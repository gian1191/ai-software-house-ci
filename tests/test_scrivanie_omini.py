"""Test che ogni omino definito in office.js abbia la sua scrivania in index.html."""
import re
import unittest
from pathlib import Path


class TestScrivanieOmini(unittest.TestCase):
    def test_ogni_desk_ha_scrivania_in_html(self):
        repo_root = Path(__file__).resolve().parents[1]
        js_path = repo_root / "templates" / "office" / "office.js"
        html_path = repo_root / "templates" / "office" / "index.html"

        js_content = js_path.read_text(encoding="utf-8")
        html_content = html_path.read_text(encoding="utf-8")

        # Estrae tutti i desk: "desk-..." da office.js
        desk_ids = re.findall(r'desk:\s*"(desk-[^"]+)"', js_content)

        # Verifica che ogni desk_id compaia come id="desk-..." in index.html
        for desk_id in desk_ids:
            self.assertIn(f'id="{desk_id}"', html_content,
                          f"Manca la scrivania {desk_id} in index.html")


if __name__ == "__main__":
    unittest.main()
