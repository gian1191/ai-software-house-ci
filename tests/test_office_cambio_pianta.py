"""Girando il telefono (soglia dei 760px) la sessione mostrata non deve svuotarsi (logica in office.js)."""

import re
import unittest
from pathlib import Path

HOUSE = Path(__file__).resolve().parent.parent
JS = (HOUSE / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestCambioPianta(unittest.TestCase):
    def test_cambio_pianta_ricarica_la_sessione(self):
        """Al cambio di pianta si ripassa da load (omini a posto + dati), come dopo una riconnessione."""
        self.assertIn('PHONE_QUERY.addEventListener("change", () => load(current)', JS)

    def test_cambio_pianta_non_svuota_e_basta(self):
        """resetOffice da solo svuota cronaca, schede e compito senza ricaricarli: non va agganciato alla soglia."""
        self.assertNotRegex(JS, r'PHONE_QUERY\.addEventListener\("change",\s*resetOffice\s*\)')

    def test_resync_ricarica_la_sessione_mostrata(self):
        """Una sola strada, a livello di modulo: in automatico la più rilevante, altrimenti quella fissata o corrente."""
        righe = re.findall(r"^(\s*)const resync = (.*)$", JS, re.M)
        self.assertEqual(len(righe), 1)
        rientro, corpo = righe[0]
        self.assertEqual(rientro, "", "resync deve essere visibile anche fuori da start()")
        self.assertIn("load(following() ? null : pinned || current)", corpo)

    def test_load_rimette_a_posto_gli_omini_e_ricarica_i_dati(self):
        corpo = JS.split("async function load(session) {")[1].split("\n}\n")[0]
        self.assertIn("resetOffice();", corpo)
        self.assertLess(corpo.index("resetOffice();"), corpo.index("feedEvents.forEach(addFeed)"))
        self.assertIn("setSession(state.session)", corpo)
        self.assertIn("handle(ev, false)", corpo)

    def test_riconnessione_usa_ancora_resync(self):
        self.assertIn('source.addEventListener("reset", resync);', JS)
        self.assertIn("if (broken) resync()", JS)


if __name__ == "__main__":
    unittest.main()
