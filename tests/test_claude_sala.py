"""Il tab «Claude al lavoro» della Sala controllo: filtri per stato, periodo e testo, e frasi in parole semplici."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
SESSIONI = [
    {"cartella": "alfa", "stato": "ferma", "secondi": 5000, "richiesta": "scrivi i test", "strumento": ""},
    {"cartella": "beta", "stato": "lavora", "secondi": 3, "richiesta": "correggi il bug", "strumento": "Bash: ls"},
    {"cartella": "gamma", "stato": "attesa", "secondi": 700, "richiesta": "", "strumento": ""},
]


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "claude_sala.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestClaudeSala(unittest.TestCase):
    def nomi(self, filtri):
        dati = esegui(f"t.filtra({json.dumps(SESSIONI)}, {json.dumps(filtri)}).map((s) => s.cartella)")
        return dati

    def test_ordine_prima_chi_lavora(self):
        self.assertEqual(self.nomi({}), ["beta", "gamma", "alfa"])

    def test_filtro_per_stato(self):
        self.assertEqual(self.nomi({"stato": "ferma"}), ["alfa"])

    def test_filtro_per_periodo(self):
        self.assertEqual(self.nomi({"periodo": "900"}), ["beta", "gamma"])

    def test_filtro_per_testo(self):
        self.assertEqual(self.nomi({"testo": "BUG"}), ["beta"])

    def test_frasi_semplici(self):
        self.assertEqual(esegui("[t.quantoFa(5), t.quantoFa(300), t.quantoFa(3600), t.quantoFa(7300)]"),
                         ["adesso", "5 min fa", "1 ora fa", "2 ore fa"])

    def test_stati_in_parole_povere(self):
        self.assertEqual(esegui("t.STATI.lavora"), "Lavora adesso")


if __name__ == "__main__":
    unittest.main()
