"""Sala controllo: periodo, giorno, limite e pagine con avanti e indietro."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
ADESSO = 1_800_000_000  # secondi
SESSIONI = [{"session": f"s{i}", "last": ADESSO - minuti * 60} for i, minuti in enumerate([1, 10, 20, 50, 300])]


def esegui(espressione):
    script = f"const t = require(process.argv[1]); const S = {json.dumps(SESSIONI)}; console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "sala_pagine.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestSalaPagine(unittest.TestCase):
    def nomi(self, filtri):
        return esegui(f"t.filtraPeriodo(S, {json.dumps(filtri)}, {ADESSO}).map((s) => s.session)")

    def test_ultimi_15_minuti(self):
        self.assertEqual(self.nomi({"periodo": "900"}), ["s0", "s1"])

    def test_ultima_mezz_ora(self):
        self.assertEqual(self.nomi({"periodo": "1800"}), ["s0", "s1", "s2"])

    def test_senza_filtro_restano_tutte(self):
        self.assertEqual(len(self.nomi({})), 5)

    def test_per_data_tiene_solo_quel_giorno(self):
        script = (
            "const t = require(process.argv[1]); const mezzogiorno = new Date(2026, 0, 15, 12).getTime() / 1000; "
            "const S = [{session: 'a', last: mezzogiorno}, {session: 'b', last: mezzogiorno + 86400}]; "
            "console.log(JSON.stringify([t.filtraPeriodo(S, {data: '2026-01-15'}, mezzogiorno).map((s) => s.session), "
            "t.filtraPeriodo(S, {data: '2026-01-16'}, mezzogiorno).map((s) => s.session)]))"
        )
        out = subprocess.run(["node", "-e", script, str(OFFICE / "sala_pagine.js")], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [["a"], ["b"]])

    def test_il_limite_taglia_le_piu_vecchie(self):
        self.assertEqual(esegui("t.limita(S, 2).map((s) => s.session)"), ["s0", "s1"])

    def test_pagine(self):
        p = esegui("t.pagina(S, 2, 2)")
        self.assertEqual([s["session"] for s in p["voci"]], ["s2", "s3"])
        self.assertEqual((p["numero"], p["pagine"], p["totale"]), (2, 3, 5))

    def test_la_pagina_resta_dentro_i_limiti(self):
        self.assertEqual(esegui("t.pagina(S, 99, 2).numero"), 3)
        self.assertEqual(esegui("t.pagina(S, -4, 2).numero"), 1)
        self.assertEqual(esegui("t.pagina([], 1, 2).pagine"), 1)


if __name__ == "__main__":
    unittest.main()
