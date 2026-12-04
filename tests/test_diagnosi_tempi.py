import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "diagnosi_tempi.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestDiagnosiTempi(unittest.TestCase):
    def test_tempi_e_pezzi_partiti(self):
        voci = "[{name: 'http://a/static/office.js?x=1', duration: 120.6}, {name: 'http://a/api/state', duration: 5}]"
        frase = esegui(f"t.riassumi({voci}, {{Traduttore: {{}}}})")
        self.assertEqual(frase, "tempi script: office.js=121ms; partiti: Traduttore=sì, SalaPagine=no")

    def test_senza_voci(self):
        self.assertEqual(esegui("t.riassumi([], {})"), "tempi script: nessuno; partiti: Traduttore=no, SalaPagine=no")


if __name__ == "__main__":
    unittest.main()
