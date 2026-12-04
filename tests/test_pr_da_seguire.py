import json
import subprocess
import unittest
from datetime import datetime, timezone

from tools import pr_da_seguire as m

ORA = datetime(2026, 11, 22, tzinfo=timezone.utc)


class TestPrDaSeguire(unittest.TestCase):
    def test_conflitto_vale_anche_se_recente(self):
        self.assertEqual(m.motivo({"mergeable": "CONFLICTING", "createdAt": "2026-11-22T00:00:00Z"}, ORA),
                         "in conflitto: da rilavorare")

    def test_ferma_solo_oltre_soglia(self):
        self.assertEqual(m.motivo({"mergeable": "MERGEABLE", "createdAt": "2026-11-15T00:00:00Z"}, ORA), "ferma da 7 giorni")
        self.assertEqual(m.motivo({"mergeable": "UNKNOWN", "createdAt": "2026-11-21T00:00:00Z"}, ORA), "conflitto in verifica")

    def test_conflitto_in_verifica_non_e_a_posto(self):
        self.assertEqual(m.motivo({"mergeable": "UNKNOWN", "createdAt": "2026-11-22T00:00:00Z"}, ORA), "conflitto in verifica")

    def test_data_rotta_non_rompe(self):
        self.assertEqual(m.motivo({"createdAt": "boh"}, ORA), "")

    def test_elenco_tutte_le_pr_e_errore_senza_cache(self):
        m._cache = None
        dati = [{"number": 5, "title": "x", "isDraft": True, "mergeable": "CONFLICTING", "createdAt": "2026-11-22T00:00:00Z", "headRefName": "ai-house/x"}]
        ok = lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps(dati), "")
        [r] = m.elenco(ok, ora=lambda: 1.0)
        self.assertEqual((r["numero"], r["bozza"], r["motivo"]), (5, True, "in conflitto: da rilavorare"))
        self.assertEqual(r["da"], "casa")
        m._cache = None
        ko = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "")
        self.assertEqual(m.elenco(ko, ora=lambda: 1.0), [])
        m._cache = None

    def test_in_errore_la_lista_vecchia_scade(self):
        dati = [{"number": 5, "title": "x", "isDraft": False, "mergeable": "MERGEABLE", "createdAt": "2026-11-24T00:00:00Z"}]
        ok = lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps(dati), "")
        ko = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "")
        m._cache = None
        m.elenco(ok, ora=lambda: 1000.0)
        self.assertEqual(len(m.elenco(ko, ora=lambda: 1300.0, scadenza=1)), 1)
        self.assertEqual(m.elenco(ko, ora=lambda: 1700.0, scadenza=1), [])
        m._cache = None


if __name__ == "__main__":
    unittest.main()
