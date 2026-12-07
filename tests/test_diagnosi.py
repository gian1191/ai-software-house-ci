import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "diagnosi.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestDiagnosi(unittest.TestCase):
    def test_errore_normale(self):
        dati = esegui("t.descrivi({message: 'x non è definito', filename: 'http://a/static/claude_sala.js', lineno: 12})")
        self.assertEqual(dati, {"messaggio": "x non è definito", "file": "claude_sala.js", "riga": "12"})

    def test_promessa_rifiutata(self):
        self.assertEqual(esegui("t.descrivi({reason: {message: 'fetch fallito'}})")["messaggio"], "fetch fallito")

    def test_evento_vuoto(self):
        self.assertEqual(esegui("t.descrivi({})")["messaggio"], "errore sconosciuto")

    def test_stato_con_tutto_acceso(self):
        frase = esegui("t.stato({Traduttore: {}, SalaPagine: {}, document: {getElementById: () => ({children: [1]})}})")
        self.assertEqual(frase, "stato pagina: Traduttore=sì, SalaPagine=sì, ClaudeSala=no, FilaCasa=no, scheda Claude costruita=sì, barra=no, stanza=sì, script=?")

    def test_stato_con_pezzi_mancanti(self):
        frase = esegui("t.stato({document: {getElementById: () => ({children: []})}})")
        self.assertEqual(frase, "stato pagina: Traduttore=no, SalaPagine=no, ClaudeSala=no, FilaCasa=no, scheda Claude costruita=no, barra=no, stanza=sì, script=?")


if __name__ == "__main__":
    unittest.main()
