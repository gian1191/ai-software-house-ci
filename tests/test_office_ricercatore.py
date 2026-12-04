"""Il Ricercatore della ricerca YouTube ha la sua scheda: non deve più parlare con la voce del Product Manager."""
import re
import unittest
from pathlib import Path

from tools import visual_office


class TestOfficeRicercatore(unittest.TestCase):
    def test_avatar_python_e_distinto_dal_pm(self):
        self.assertEqual(visual_office.AVATAR_OF["Ricercatore"], "ricercatore")
        self.assertNotEqual(visual_office.AVATAR_OF["Ricercatore"], visual_office.AVATAR_OF["Product_Manager"])
        self.assertNotEqual(visual_office.AVATAR_OF["Ricercatore"], visual_office.AVATAR_OF["Researcher"])

    def test_js_mappa_il_nodo_sulla_scheda_giusta(self):
        js = Path("templates/office/office.js").read_text(encoding="utf-8")
        self.assertIn('Ricercatore: "ricercatore"', js)
        self.assertNotIn('Ricercatore: "pm"', js)
        self.assertRegex(js, r'ricercatore:\s*\{\s*name: "Ricercatore"')
        self.assertRegex(js, r'ricercatore:\s*\{\s*home:')  # posti anche per il telefono

    def test_scrivania_nella_pagina(self):
        html = Path("templates/office/index.html").read_text(encoding="utf-8")
        self.assertIn('id="desk-ricercatore"', html)

    def test_snapshot_riprende_l_ultimo_evento_del_ricercatore(self):
        src = Path("tools/visual_office.py").read_text(encoding="utf-8")
        self.assertTrue(re.search(r'event\["avatar"\] in \([^)]*"ricercatore"', src))


if __name__ == "__main__":
    unittest.main()
