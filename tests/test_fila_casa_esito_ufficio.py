import json
import subprocess
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "templates" / "office" / "fila_casa.js"


def node(espressione: str):
    codice = f"const f = require({json.dumps(str(JS))}); console.log(JSON.stringify({espressione}));"
    return json.loads(subprocess.run(["node", "-e", codice], capture_output=True, text=True, check=True).stdout)


class TestFilaCasaEsitoUfficio(unittest.TestCase):
    def test_esiti(self):
        casi = {
            "✅ approvato dopo 1 cicli (sessione 'x')": "Finito, approvato dal Revisore",
            "⚠️ non approvato entro i cicli massimi": "Finito, da rifare",
            "❌ Servizi non pronti: sistemali e rilancia.": "Non partito: servizi non pronti",
            "": "Esito non registrato",
        }
        for dettaglio, atteso in casi.items():
            self.assertEqual(node(f"f.esito({json.dumps(dettaglio)})"), atteso)

    def test_frasi_di_stato_e_ordine(self):
        self.assertEqual(node('f.frase({stato:"in attesa"})'), "In testa alla fila, in attesa che parta")
        self.assertEqual(node('f.frase({stato:"in corso"})'), "La casa ci sta lavorando")
        ordinate = node('f.ordina([{nome:"c",stato:"in coda"},{nome:"a",stato:"in attesa"}]).map(v=>v.nome)')
        self.assertEqual(ordinate, ["a", "c"])


if __name__ == "__main__":
    unittest.main()
