import re
import unittest
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parent.parent / "templates" / "office" / "office.css"
HTML_PATH = Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html"

CSS = CSS_PATH.read_text(encoding="utf-8")
HTML = HTML_PATH.read_text(encoding="utf-8")


class TestFiltriSalaACapo(unittest.TestCase):
    def test_regola_filters_esiste_e_ha_flex_wrap(self):
        # Trova la regola .filters nel CSS (gestisce spazi, a capo, minificazione)
        pattern = re.compile(r"\.filters\s*\{[^}]*\}", re.DOTALL)
        match = pattern.search(CSS)
        self.assertIsNotNone(match, "Regola .filters non trovata nel CSS")
        rule = match.group(0)
        # Verifica che flex-wrap: wrap sia presente nella regola (spazi flessibili)
        self.assertRegex(rule, r"flex-wrap\s*:\s*wrap")

    def test_pulsante_fila_presente_in_index(self):
        # Verifica che esista un bottone con data-filter="fila" (singolo o doppio apice)
        self.assertRegex(HTML, r'data-filter=["\']fila["\']')


if __name__ == "__main__":
    unittest.main()
