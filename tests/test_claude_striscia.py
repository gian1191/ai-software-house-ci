"""Striscia in alto della Sala controllo: riassunto delle sessioni Claude attive."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "claude_striscia.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestClaudeStriscia(unittest.TestCase):
    def test_lista_vuota(self):
        self.assertEqual(esegui("t.riassunto([])"), "Nessuna sessione Claude attiva adesso.")

    def test_una_che_lavora(self):
        self.assertEqual(esegui("t.riassunto([{stato:'lavora'}])"), "Claude: 1 al lavoro.")

    def test_una_in_attesa(self):
        self.assertEqual(esegui("t.riassunto([{stato:'attesa'}])"), "Claude: 1 in attesa.")

    def test_una_ferma_ignorata(self):
        self.assertEqual(esegui("t.riassunto([{stato:'ferma'}])"), "Nessuna sessione Claude attiva adesso.")

    def test_valore_non_valido_none(self):
        self.assertEqual(esegui("t.riassunto(null)"), "Nessuna sessione Claude attiva adesso.")

    def test_misto_lavora_e_attesa(self):
        self.assertEqual(esegui("t.riassunto([{stato:'lavora'},{stato:'attesa'},{stato:'lavora'}])"), "Claude: 2 al lavoro, 1 in attesa.")


if __name__ == "__main__":
    unittest.main()
