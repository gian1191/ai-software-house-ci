import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import rilancio


class RilancioNonApprovataTest(unittest.TestCase):
    def _sessione(self, d, nome="S1"):
        c = Path(d) / nome
        c.mkdir()
        eventi = [{"phase": "start", "task": "fai la cosa"}, {"phase": "session_end", "outcome": "rejected", "task": "fai la cosa"}]
        (c / "events.jsonl").write_text("\n".join(json.dumps(e) for e in eventi), encoding="utf-8")

    def test_non_approvata_crea_ordine_nuovo_senza_thread_id(self):
        with tempfile.TemporaryDirectory() as d:
            self._sessione(d)
            lancia = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout=""))
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                r = rilancio.rilancia(Path(d), "S1", "non approvata", 0, lancia=lancia)
            self.assertTrue(r["ok"])
            comando = lancia.call_args[0][0]
            self.assertNotIn("--thread-id", comando)
            testo = comando[comando.index("--task") + 1]
            self.assertIn("fai la cosa", testo)
            self.assertIn("handoff.md", testo)

    def test_errore_resta_come_prima(self):
        with tempfile.TemporaryDirectory() as d:
            self._sessione(d)
            (Path(d) / "S1" / "events.jsonl").write_text(json.dumps({"phase": "error"}), encoding="utf-8")
            lancia = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout=""))
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                rilancio.rilancia(Path(d), "S1", "errore", 0, lancia=lancia)
            self.assertIn("--thread-id", lancia.call_args[0][0])

    def test_senza_lavoro_originale(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "S2").mkdir()
            lancia = mock.Mock()
            with mock.patch.object(rilancio, "progetto_della_sessione", return_value=Path(d)):
                r = rilancio.rilancia(Path(d), "S2", "non approvata", 0, lancia=lancia)
            self.assertFalse(r["ok"])
            lancia.assert_not_called()


if __name__ == "__main__":
    unittest.main()
