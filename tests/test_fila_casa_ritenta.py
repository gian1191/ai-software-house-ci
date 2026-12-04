import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "fila_casa.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def leggi_sorgente():
    return (OFFICE / "fila_casa.js").read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestFilaCasaRitenta(unittest.TestCase):
    def test_messaggio_fila_vuota(self):
        self.assertEqual(esegui("t.messaggioFila(0, true)"), "La fila è vuota.")

    def test_messaggio_fila_non_vuota_senza_errori(self):
        self.assertEqual(esegui("t.messaggioFila(0, false)"), "")

    def test_messaggio_fila_con_errori(self):
        msg = esegui("t.messaggioFila(1, false)")
        self.assertIn("riprovo", msg)

    def test_sorgente_contiene_aria_pressed(self):
        src = leggi_sorgente()
        self.assertIn("aria-pressed", src)
