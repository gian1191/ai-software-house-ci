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


def voce(nome, stato, dettaglio=""):
    return {"nome": nome, "stato": stato, "dettaglio": dettaglio}


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestFilaCasaOrdini(unittest.TestCase):
    def test_frasi_semplici(self):
        self.assertEqual(esegui(f"t.frase({json.dumps(voce('a', 'in coda'))})"), "In attesa del suo turno")
        self.assertEqual(esegui(f"t.frase({json.dumps(voce('a', 'in corso'))})"), "La casa ci sta lavorando")

    def test_esito_dei_finiti(self):
        self.assertEqual(esegui("t.esito('2026-11-04 10:00 ✅ approvato dopo 1 cicli')"), "Finito, approvato dal Revisore")
        self.assertEqual(esegui("t.esito('Non approvata entro i cicli massimi')"), "Finito, da rifare")
        self.assertEqual(esegui("t.esito('')"), "Esito non registrato")

    def test_ordine_di_visualizzazione(self):
        lista = [voce("f1", "finito"), voce("c1", "in coda"), voce("r", "in corso"), voce("f2", "finito"), voce("c2", "in coda")]
        nomi = esegui(f"t.ordina({json.dumps(lista)}, 1).map((v) => v.nome)")
        self.assertEqual(nomi, ["r", "c1", "c2", "f2"])


if __name__ == "__main__":
    unittest.main()
