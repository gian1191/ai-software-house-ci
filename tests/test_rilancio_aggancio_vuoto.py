import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import rilancio


def _sessione(radice, nome, fasi):
    cartella = Path(radice) / nome
    cartella.mkdir()
    (cartella / "events.jsonl").write_text("\n".join(json.dumps({"phase": f}) for f in fasi), encoding="utf-8")


class RilancioAggancioVuotoTest(unittest.TestCase):
    def test_sessione_finita_non_lancia_niente(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(d, "S1", ["session_start", "session_end"])
            lancia = mock.Mock()
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                r = rilancio.rilancia(Path(d), "S1", "errore", 0, lancia=lancia)
            self.assertFalse(r["ok"])
            self.assertIn("già finita", r["testo"])
            lancia.assert_not_called()

    def test_interrotta_si_puo_riprendere(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / "S3"
            cartella.mkdir()
            (cartella / "events.jsonl").write_text(json.dumps({"phase": "session_end", "outcome": "interrupted"}), encoding="utf-8")
            lancia = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout=""))
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                r = rilancio.rilancia(Path(d), "S3", "interrotta", 0, lancia=lancia)
            self.assertTrue(r["ok"])

    def test_tetto_di_tentativi(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(d, "S2", ["session_start"])
            lancia = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout=""))
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)), \
                 mock.patch.object(rilancio, "ATTESA_DOPPIO", 0):
                esiti = [rilancio.rilancia(Path(d), "S2", "interrotta", 0, lancia=lancia)["ok"] for _ in range(3)]
            self.assertEqual(esiti, [True, True, False])
            self.assertEqual(lancia.call_count, 2)


if __name__ == "__main__":
    unittest.main()
