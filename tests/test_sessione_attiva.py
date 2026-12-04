"""Una sessione nuova (nome assente da `ps`) è viva se ha scritto eventi da poco."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_locali, sessione_attiva


class SessioneAttivaTest(unittest.TestCase):
    def test_eventi_recenti_e_vecchi(self):
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            (runs / "S1").mkdir()
            ev = runs / "S1" / "events.jsonl"
            ev.write_text("{}")
            self.assertTrue(sessione_attiva.eventi_recenti("S1", runs))
            vecchio = time.time() - 3600
            os.utime(ev, (vecchio, vecchio))
            self.assertFalse(sessione_attiva.eventi_recenti("S1", runs))
            self.assertFalse(sessione_attiva.eventi_recenti("manca", runs))
            self.assertFalse(sessione_attiva.eventi_recenti("../x", runs))

    def test_rami_locali_vede_viva_senza_nome_in_ps(self):
        ps = mock.Mock(returncode=0, stdout="python start_house.py --task x")
        with mock.patch.object(sessione_attiva, "eventi_recenti", return_value=True):
            self.assertTrue(pulizia_rami_locali._sessione_viva("ai-house/S1", lambda *a, **k: ps))
        with mock.patch.object(sessione_attiva, "eventi_recenti", return_value=False):
            self.assertFalse(pulizia_rami_locali._sessione_viva("ai-house/S1", lambda *a, **k: ps))


if __name__ == "__main__":
    unittest.main()
