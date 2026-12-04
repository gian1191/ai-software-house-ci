import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
SESSIONI = [{"session": s, "status": stato, "last": 1} for s, stato in
            [("a", "errore"), ("b", "rilanciata"), ("c", "interrotta"), ("d", "non approvata")]]


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestRilanciaTutteSaltaLeRilanciate(unittest.TestCase):
    def test_le_rilanciate_non_si_rilanciano_di_nuovo(self):
        script = f"const t = require(process.argv[1]); console.log(JSON.stringify(t.daRilanciare({json.dumps(SESSIONI)}).map((s) => s.session).sort()))"
        out = subprocess.run(["node", "-e", script, str(OFFICE / "rilancia_pulsante.js")], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), ["a", "c", "d"])

    def test_una_rilanciata_non_ha_il_pulsante_rilancia(self):
        script = "const t = require(process.argv[1]); console.log(JSON.stringify(t.puoRilanciare('rilanciata')))"
        out = subprocess.run(["node", "-e", script, str(OFFICE / "rilancia_pulsante.js")], capture_output=True, text=True, check=True)
        self.assertFalse(json.loads(out.stdout))


if __name__ == "__main__":
    unittest.main()
