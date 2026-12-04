import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

from tools import pr_chiudi, pulizia_automatica, rami_protetti, sessioni_superate_giro, unione_pr


class ProtettiTest(unittest.TestCase):
    def test_protetti_in_ogni_forma(self):
        for r in ("main", "master", "HEAD", "sviluppo", "origin/sviluppo", "refs/heads/sviluppo", " Sviluppo ", ""):
            self.assertTrue(rami_protetti.protetto(r), r)

    def test_rami_normali(self):
        for r in ("ai/x", "ai-house/Ai-Software-House-1", "origin/ai/x"):
            self.assertFalse(rami_protetti.protetto(r), r)
        self.assertEqual(rami_protetti.comando_cancella("origin/ai/x"), ["git", "push", "origin", "--delete", "ai/x"])

    def test_comando_rifiutato(self):
        with self.assertRaises(ValueError):
            rami_protetti.comando_cancella("sviluppo")

    def test_pr_chiudi_non_tocca_sviluppo(self):
        chiamate = []
        ok, _ = pr_chiudi.chiudi(687, "sviluppo", "prova", lambda c, **k: chiamate.append(c) or SimpleNamespace(returncode=0))
        self.assertFalse(ok)
        self.assertEqual(chiamate, [])

    def test_unione_pr_rifiuta_head_sviluppo(self):
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(687, "sviluppo", "/x", "r")

    def test_superate_non_valido(self):
        self.assertFalse(sessioni_superate_giro._ramo_valido("sviluppo"))

    def test_pulizia_automatica_salta_sviluppo(self):
        chiamate = []
        finto = lambda c, cwd=None, **k: chiamate.append(c) or SimpleNamespace(returncode=0, stdout="", stderr="")  # noqa: E731
        with mock.patch.object(pulizia_automatica, "_run", finto):
            righe = pulizia_automatica.esegui([{"ramo": "sviluppo", "azione": "chiudi_pr", "motivo": "x", "pr": 687}], Path("."), scrivi=lambda *_: None)
        self.assertFalse([c for c in chiamate if "close" in c or "--delete" in c])
        self.assertTrue(any("protetto" in r for r in righe))


if __name__ == "__main__":
    unittest.main()
