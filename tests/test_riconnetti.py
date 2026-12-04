import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"

PREPARA = """
const { crea } = require(process.argv[1]);
const aperti = [];
class Finto {
  constructor(url) { this.url = url; this.chiuso = false; this.tipi = {}; aperti.push(this); }
  addEventListener(t, f) { this.tipi[t] = f; }
  close() { this.chiuso = true; }
}
let timerFn = null, fermato = false, rispondeOk = true, mostrato = [];
const env = {
  EventSource: Finto,
  fetch: async () => ({ ok: rispondeOk }),
  mostra: (on) => mostrato.push(on),
  setInterval: (f) => { timerFn = f; fermato = false; return 1; },
  clearInterval: () => { fermato = true; },
};
const c = crea(env);
const resets = [];
c.addEventListener("reset", () => resets.push(1));
c.apri("/api/events");
"""


def esegui(corpo):
    script = PREPARA + "(async () => {" + corpo + "})()"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "riconnetti.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestRiconnetti(unittest.TestCase):
    def test_apertura_mostra_verde(self):
        r = esegui("aperti[0].onopen(); console.log(JSON.stringify({m: mostrato, rotto: c.interrotto()}))")
        self.assertEqual(r, {"m": [True], "rotto": False})

    def test_errore_avvia_la_riserva_e_il_dato_riporta_verde(self):
        r = esegui("aperti[0].onerror(); await timerFn(); console.log(JSON.stringify({m: mostrato, resets: resets.length, rotto: c.interrotto()}))")
        self.assertEqual(r, {"m": [False, True], "resets": 1, "rotto": True})

    def test_riserva_che_fallisce_resta_rossa(self):
        r = esegui("aperti[0].onerror(); rispondeOk = false; await timerFn(); console.log(JSON.stringify({m: mostrato, resets: resets.length}))")
        self.assertEqual(r, {"m": [False, False], "resets": 0})

    def test_flusso_riaperto_ferma_la_riserva(self):
        r = esegui("aperti[0].onerror(); aperti[0].onopen(); console.log(JSON.stringify({fermato, rotto: c.interrotto()}))")
        self.assertEqual(r, {"fermato": True, "rotto": False})

    def test_riparti_chiude_il_vecchio_apre_uno_nuovo_e_ricarica(self):
        r = esegui("c.riparti(); console.log(JSON.stringify({n: aperti.length, vecchioChiuso: aperti[0].chiuso, resets: resets.length}))")
        self.assertEqual(r, {"n": 2, "vecchioChiuso": True, "resets": 1})

    def test_gli_eventi_della_pagina_arrivano_anche_dopo_la_riapertura(self):
        r = esegui("const visti = []; c.addEventListener('agent', (e) => visti.push(e.data)); c.riparti(); aperti[1].tipi.agent({data: 'x'}); console.log(JSON.stringify(visti))")
        self.assertEqual(r, ["x"])


if __name__ == "__main__":
    unittest.main()
