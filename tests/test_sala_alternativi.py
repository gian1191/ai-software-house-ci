import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def scegli(stato, campo, valore):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify(t.scegli({json.dumps(stato)}, {json.dumps(campo)}, {json.dumps(valore)})))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "sala_pagine.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestSalaAlternativi(unittest.TestCase):
    def test_scegliere_il_periodo_svuota_il_giorno(self):
        nuovo = scegli({"periodo": "", "data": "2026-11-03", "numero": 4}, "periodo", "900")
        self.assertEqual(nuovo, {"periodo": "900", "data": "", "numero": 1})

    def test_scegliere_il_giorno_svuota_il_periodo(self):
        nuovo = scegli({"periodo": "900", "data": "", "numero": 2}, "data", "2026-11-03")
        self.assertEqual(nuovo, {"periodo": "", "data": "2026-11-03", "numero": 1})

    def test_svuotare_un_campo_non_tocca_l_altro(self):
        nuovo = scegli({"periodo": "", "data": "2026-11-03", "numero": 1}, "periodo", "")
        self.assertEqual(nuovo["data"], "2026-11-03")


if __name__ == "__main__":
    unittest.main()
