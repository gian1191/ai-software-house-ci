import re
import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestPercorsoDiretto(unittest.TestCase):
    def test_esiste_il_controllo_della_stessa_stanza(self):
        self.assertIn("function sameRoom(fromId, toId)", JS)

    def test_la_consegna_nella_stessa_stanza_va_dritta(self):
        corpo = JS.split("function handoff(")[1].split("function deliver(")[0]
        self.assertIn("sameRoom(fromId, toId) ? [to.visit]", corpo)

    def test_le_stanze_diverse_hanno_ancora_il_loro_percorso(self):
        corpo = JS.split("function handoff(")[1].split("function deliver(")[0]
        self.assertIn("phoneRoute(fromId, toId)", corpo)
        self.assertIn("[from.door, DOOR_Y], [from.door, CORRIDOR_Y]", corpo)

    def test_tutta_la_squadra_sta_nella_stessa_striscia(self):
        righe = {a: re.search(rf"\n  {a}:.*?home: \[[\d.]+, ([\d.]+)\]", JS, re.S) for a in ("planner", "researcher", "skeptic", "synthesizer", "ricercatore")}
        self.assertEqual({float(m.group(1)) for m in righe.values()}, {95.5})


if __name__ == "__main__":
    unittest.main()
