import unittest

from tools import rilancio_utile as r


def _ctrl(testo):
    return {"node": "Controlli_Automatici", "phase": "end", "text": "❌ Controlli falliti: " + testo}


class RilancioUtileTest(unittest.TestCase):
    def test_stesso_errore_no(self):
        ev = [_ctrl("Type check mypy fallito [no-redef]")] * 4
        si, motivo = r.rilancio_utile(ev)
        self.assertFalse(si)
        self.assertIn("Stesso errore", motivo)

    def test_interrotta_con_controlli_verdi_si(self):
        self.assertEqual(r.rilancio_utile([{"phase": "session_end", "outcome": "interrupted"}]), (True, ""))

    def test_errori_diversi_si(self):
        ev = [_ctrl("Type check mypy fallito [no-redef]"), _ctrl("FAIL: test_uno")]
        self.assertTrue(r.rilancio_utile(ev)[0])

    def test_search_sei_o_piu_no(self):
        ev = [{"phase": "x", "text": "SEARCH non corrisponde"}] * 6
        self.assertFalse(r.rilancio_utile(ev)[0])
        self.assertTrue(r.rilancio_utile(ev[:5])[0])


class AggancioTest(unittest.TestCase):
    def test_rilancio_rifiutato_con_stesso_errore(self):
        import json, tempfile
        from pathlib import Path
        from unittest import mock
        from tools import rilancio
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "S"
            c.mkdir()
            (c / "events.jsonl").write_text("\n".join(json.dumps(e) for e in [_ctrl("FAIL: test_x")] * 3), encoding="utf-8")
            lancia = mock.Mock()
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                esito = rilancio.rilancia(Path(d), "S", "errore", 0, lancia=lancia)
            self.assertFalse(esito["ok"])
            lancia.assert_not_called()


if __name__ == "__main__":
    unittest.main()
