import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
ORA = 3600


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "rilancia_pulsante.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestRilanciaTutteFiltri(unittest.TestCase):
    ADESSO = 1_000_000
    SESSIONI = [{"session": "ora", "last": ADESSO - 1 * ORA // 2}, {"session": "5ore", "last": ADESSO - 5 * ORA},
                {"session": "20ore", "last": ADESSO - 20 * ORA}, {"session": "30ore", "last": ADESSO - 30 * ORA}]

    def nomi(self, ore):
        return esegui(f"t.recenti({json.dumps(self.SESSIONI)}, {ore}, {self.ADESSO}).map((s) => s.session)")

    def test_il_periodo_lo_sceglie_l_utente(self):
        self.assertEqual(self.nomi(1), ["ora"])
        self.assertEqual(self.nomi(6), ["ora", "5ore"])

    def test_mai_oltre_24_ore(self):
        self.assertEqual(self.nomi(24), ["ora", "5ore", "20ore"])
        self.assertEqual(self.nomi(99), ["ora", "5ore", "20ore"])

    def test_tutte_rilancia_solo_le_non_riuscite(self):
        sessioni = [{"session": s, "status": stato, "last": 1} for s, stato in
                    [("a", "errore"), ("b", "non approvata"), ("c", "interrotta"), ("d", "interrotta?"), ("e", "ferma?"),
                     ("f", "in corso"), ("g", "approvata"), ("h", "finita")]]
        nomi = esegui(f"t.daRilanciare({json.dumps(sessioni)}).map((s) => s.session).sort()")
        self.assertEqual(nomi, ["a", "b", "c", "d"])


if __name__ == "__main__":
    unittest.main()
