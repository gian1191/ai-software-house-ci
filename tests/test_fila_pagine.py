import json
import shutil
import subprocess
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
JS = BASE / "templates" / "office" / "fila_pagine.js"


def esegui(lista_json, numero, per_pagina=10):
    """Chiama pagina() con node e restituisce il risultato."""
    codice = f"const {{pagina}} = require({json.dumps(str(JS))}); console.log(JSON.stringify(pagina({lista_json}, {numero}, {per_pagina})));"
    uscita = subprocess.run(["node", "-e", codice], capture_output=True, text=True, check=True)
    return json.loads(uscita.stdout)


@unittest.skipUnless(shutil.which("node"), "node non è installato")
class TestFilaPagine(unittest.TestCase):
    def test_lista_vuota_ha_una_pagina(self):
        r = esegui("[]", 1)
        self.assertEqual((r["voci"], r["pagina"], r["pagine"], r["totale"]), ([], 1, 1, 0))

    def test_una_sola_pagina(self):
        r = esegui("[1,2,3]", 1)
        self.assertEqual((r["voci"], r["pagine"]), ([1, 2, 3], 1))

    def test_venticinque_voci_in_tre_pagine(self):
        lista = json.dumps(list(range(25)))
        self.assertEqual(esegui(lista, 1)["voci"], list(range(10)))
        self.assertEqual(esegui(lista, 2)["voci"], list(range(10, 20)))
        r = esegui(lista, 3)
        self.assertEqual((r["voci"], r["pagine"], r["totale"]), (list(range(20, 25)), 3, 25))

    def test_pagina_fuori_limite_viene_riportata_dentro(self):
        lista = json.dumps(list(range(25)))
        self.assertEqual(esegui(lista, 99)["pagina"], 3)
        self.assertEqual(esegui(lista, 0)["pagina"], 1)
        self.assertEqual(esegui(lista, -4)["pagina"], 1)


class TestFilaPagineTesto(unittest.TestCase):
    def test_pulsanti_e_scritta_in_italiano(self):
        testo = JS.read_text(encoding="utf-8")
        for parola in ("Indietro", "Avanti", "Pagina ${stato.pagina} di ${stato.pagine}"):
            self.assertIn(parola, testo)

    def test_niente_innerhtml(self):
        self.assertNotIn("innerHTML", JS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
