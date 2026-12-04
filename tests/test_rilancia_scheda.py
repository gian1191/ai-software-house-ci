"""Il pulsante Rilancia sulla scheda della sessione: solo per le sessioni non riuscite."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "rilancia_scheda.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestRilanciaScheda(unittest.TestCase):
    def test_compare_solo_per_le_sessioni_non_riuscite(self):
        for stato in ("errore", "non approvata", "interrotta", "interrotta?"):
            self.assertTrue(esegui(f"t.puoRilanciareScheda({json.dumps(stato)})"), stato)

    def test_non_compare_per_completate_approvate_in_corso_o_ferme(self):
        for stato in ("finita", "approvata", "in corso", "ferma?", "", None):
            self.assertFalse(esegui(f"t.puoRilanciareScheda({json.dumps(stato)})"), stato)

    def test_la_domanda_dice_cosa_succede(self):
        testo = esegui("t.domanda('s1')")
        self.assertIn("«s1»", testo)
        self.assertIn("modelli gratuiti", testo)


if __name__ == "__main__":
    unittest.main()
