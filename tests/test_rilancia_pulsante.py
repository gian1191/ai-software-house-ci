"""Il pulsante Rilancia dell'ufficio: quando si può usare, la domanda in parole semplici e «Rilancia tutte» una alla volta."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); Promise.resolve({espressione}).then((v) => console.log(JSON.stringify(v)))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "rilancia_pulsante.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestRilanciaPulsante(unittest.TestCase):
    def test_solo_ferme_o_in_errore(self):
        for stato in ("errore", "ferma?", "interrotta", "interrotta?"):
            self.assertTrue(esegui(f"t.puoRilanciare({json.dumps(stato)})"))
        for stato in ("in corso", "approvata", "non approvata", "finita", ""):
            self.assertFalse(esegui(f"t.puoRilanciare({json.dumps(stato)})"))

    def test_la_domanda_dice_cosa_succede(self):
        testo = esegui("t.domanda('s1')")
        self.assertIn("«s1»", testo)
        self.assertIn("modelli gratuiti", testo)

    def test_tutte_una_alla_volta(self):
        sessioni = [{"session": "a", "status": "errore", "last": 1}, {"session": "b", "status": "interrotta", "last": 5},
                    {"session": "c", "status": "approvata", "last": 9}]
        prime = esegui(f"t.daRilanciare({json.dumps(sessioni)}).map((s) => s.session)")
        self.assertEqual(prime, ["b", "a"])
        dopo = esegui(f"t.daRilanciare({json.dumps(sessioni)}, ['b']).map((s) => s.session)")
        self.assertEqual(dopo, ["a"])

    def test_casa_libera_solo_senza_sessioni_in_corso(self):
        self.assertFalse(esegui("t.casaLibera([{status: 'in corso'}, {status: 'errore'}])"))
        self.assertTrue(esegui("t.casaLibera([{status: 'errore'}, {status: 'approvata'}])"))

    def test_invio_con_intestazione_dell_ufficio(self):
        espressione = (
            "(async () => { let visto; const finta = async (url, opzioni) => { visto = {url, opzioni}; "
            "return {json: async () => ({ok: true, testo: 'fatto'})}; }; "
            "const esito = await t.invia('s1', finta); "
            "return [esito, visto.url, visto.opzioni.headers['X-Ufficio'], JSON.parse(visto.opzioni.body).session]; })()"
        )
        esito, url, intestazione, sessione = esegui(espressione)
        self.assertEqual(esito, {"ok": True, "testo": "fatto"})
        self.assertEqual((url, intestazione, sessione), ("/api/rilancia", "1", "s1"))

    def test_se_l_ufficio_non_risponde_lo_dice(self):
        espressione = "t.invia('s1', async () => { throw new Error('giù'); })"
        esito = esegui(espressione)
        self.assertFalse(esito["ok"])
        self.assertIn("riprova", esito["testo"])


if __name__ == "__main__":
    unittest.main()
