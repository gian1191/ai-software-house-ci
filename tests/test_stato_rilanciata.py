import json
import tempfile
import time
import unittest
from pathlib import Path

from tools import rilancio, visual_office


class TestStatoRilanciata(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        cartella = self.runs / "s1"
        cartella.mkdir()
        evento = {"phase": "session_end", "session": "s1", "project": "p", "ts": time.time() - 300, "outcome": "interrupted"}
        (cartella / "events.jsonl").write_text(json.dumps(evento) + "\n", encoding="utf-8")

    def stato(self):
        office = visual_office.Office(self.runs)
        office.scan()
        return office.summaries()[0]["status"]

    def test_dopo_il_rilancio_lo_stato_e_rilanciata(self):
        (self.runs / "s1" / rilancio.SEGNO).touch()
        self.assertEqual(self.stato(), "rilanciata")

    def test_senza_rilancio_resta_com_e(self):
        self.assertEqual(self.stato(), "interrotta")


if __name__ == "__main__":
    unittest.main()
