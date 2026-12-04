import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class SendJsonEscapeTest(unittest.TestCase):
    def test_send_json_passa_da_html_escape(self):
        testo = (BASE / "tools" / "visual_office.py").read_text(encoding="utf-8")
        self.assertIn("html.escape(testo, quote=False)", testo)

    def test_html_escape_non_cambia_il_json_gia_protetto(self):
        import html
        import json

        testo = json.dumps({"a": "<b>&\"x\"</b>"})
        for c, s in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e")):
            testo = testo.replace(c, s)
        self.assertEqual(html.escape(testo, quote=False), testo)
        self.assertEqual(json.loads(testo), {"a": "<b>&\"x\"</b>"})


if __name__ == "__main__":
    unittest.main()
