import json
import tempfile
import unittest
from pathlib import Path

from tools import rilancio_vuoto


def _sessione(radice, nome, fasi):
    cartella = Path(radice) / nome
    cartella.mkdir()
    (cartella / "events.jsonl").write_text("\n".join(json.dumps({"phase": f}) for f in fasi), encoding="utf-8")


class RilancioVuotoTest(unittest.TestCase):
    def test_sessione_finita_non_si_rilancia(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(d, "S1", ["session_start", "llm", "session_end"])
            si, motivo = rilancio_vuoto.puo_rilanciare(Path(d), "S1", 1000.0)
            self.assertFalse(si)
            self.assertIn("già finita", motivo)

    def test_sessione_non_finita_si_rilancia(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(d, "S2", ["session_start", "llm"])
            self.assertEqual(rilancio_vuoto.puo_rilanciare(Path(d), "S2", 1000.0), (True, ""))

    def test_tetto_di_due_tentativi_con_pausa(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(d, "S3", ["session_start"])
            rilancio_vuoto.registra_tentativo(Path(d), "S3", 1000.0)
            rilancio_vuoto.registra_tentativo(Path(d), "S3", 1002.0)
            si, motivo = rilancio_vuoto.puo_rilanciare(Path(d), "S3", 1004.0)
            self.assertFalse(si)
            self.assertIn("riprova dopo", motivo)
            dopo = 1000.0 + rilancio_vuoto.FINESTRA + 1
            self.assertEqual(rilancio_vuoto.puo_rilanciare(Path(d), "S3", dopo), (True, ""))

    def test_sessione_senza_eventi_o_file_rotto(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "S4").mkdir()
            self.assertFalse(rilancio_vuoto.sessione_finita(Path(d), "S4"))
            (Path(d) / "S4" / ".rilanci.json").write_text("non json", encoding="utf-8")
            self.assertEqual(rilancio_vuoto.puo_rilanciare(Path(d), "S4", 1000.0), (True, ""))


if __name__ == "__main__":
    unittest.main()
