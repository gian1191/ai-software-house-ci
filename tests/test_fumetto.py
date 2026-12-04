import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "fumetto.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestFumetto(unittest.TestCase):
    def test_se_ci_sta_non_si_sposta(self):
        self.assertEqual(esegui("t.spostamento(300, 375)"), 0)

    def test_se_esce_a_destra_si_sposta_a_sinistra(self):
        self.assertEqual(esegui("t.spostamento(425, 375)"), -54)

    def test_il_margine_si_puo_cambiare(self):
        self.assertEqual(esegui("t.spostamento(375, 375, 0)"), 0)
        self.assertEqual(esegui("t.spostamento(380, 375, 0)"), -5)

    def test_senza_elementi_non_fa_niente(self):
        self.assertIsNone(esegui("t.tieniDentro(null, null) ?? null"))


if __name__ == "__main__":
    unittest.main()
