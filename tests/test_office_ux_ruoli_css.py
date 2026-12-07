"""Test di coerenza tra templates/office/app_ruoli.css e app_ruoli.json.

Ogni ruolo e ogni riserva deve avere le sue due variabili CSS
(--ruolo-<id>-scena e --ruolo-<id>-scheda) con lo stesso colore del json.
Il neutro ha le sue due variabili.
"""
import json
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
RUOLI_JSON = REPO_ROOT / "templates" / "office" / "app_ruoli.json"
RUOLI_CSS = REPO_ROOT / "templates" / "office" / "app_ruoli.css"

VAR_RE = re.compile(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;")


class TestOfficeUxRuoliCss(unittest.TestCase):
    """Controlla che il foglio di stile dei ruoli copi bene il json."""

    def setUp(self):
        self.assertTrue(RUOLI_CSS.exists(), f"File non trovato: {RUOLI_CSS}")
        self.data = json.loads(RUOLI_JSON.read_text(encoding="utf-8"))
        self.vars = {
            name: value.lower()
            for name, value in VAR_RE.findall(RUOLI_CSS.read_text(encoding="utf-8"))
        }

    def _controlla(self, prefisso, scena, scheda):
        with self.subTest(ruolo=prefisso):
            self.assertIn(f"ruolo-{prefisso}-scena", self.vars)
            self.assertIn(f"ruolo-{prefisso}-scheda", self.vars)
            self.assertEqual(self.vars[f"ruolo-{prefisso}-scena"], scena.lower())
            self.assertEqual(self.vars[f"ruolo-{prefisso}-scheda"], scheda.lower())

    def test_ogni_ruolo_ha_le_sue_variabili_con_lo_stesso_colore(self):
        for ruolo in self.data["ruoli"]:
            self._controlla(ruolo["id"], ruolo["scena"], ruolo["scheda"])

    def test_ogni_riserva_ha_le_sue_variabili_con_lo_stesso_colore(self):
        for r in self.data["riserva"]:
            self._controlla(r["id"], r["scena"], r["scheda"])

    def test_neutro_ha_le_sue_variabili_con_lo_stesso_colore(self):
        self._controlla("neutro", self.data["neutro"]["scena"], self.data["neutro"]["scheda"])

    def test_nessuna_variabile_ruolo_in_piu_del_json(self):
        attesi = set()
        for ruolo in self.data["ruoli"] + self.data["riserva"] + [{"id": "neutro"}]:
            attesi.add(f"ruolo-{ruolo['id']}-scena")
            attesi.add(f"ruolo-{ruolo['id']}-scheda")
        trovati = {n for n in self.vars if n.startswith("ruolo-")}
        self.assertEqual(trovati, attesi)


if __name__ == "__main__":
    unittest.main()
