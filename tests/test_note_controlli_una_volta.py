import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests import test_house


class NotaControlliUnaVoltaTest(unittest.TestCase):
    def test_la_nota_dei_controlli_automatici_esce_una_sola_volta(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = test_house.QuickChecksTest()
            nodes, state = case.make(tmp, "uno\n", "due\n")
            auto = {"command": "true", "tool": "ruff"}
            said = []
            with mock.patch.object(orch.workspace, "auto_check", return_value=auto), \
                    mock.patch.object(orch.visual_office, "emit", side_effect=lambda *a, **k: said.append(a[2])):
                nodes.quick_checks(state, Path(state["worktree"]))
                nodes.quick_checks(state, Path(state["worktree"]))
        notes = [t for t in said if "regole minime" in t]
        self.assertEqual(len(notes), 2)  # lint e typecheck, una volta ciascuno, non una per ciclo
        self.assertTrue(all("È normale" in t for t in notes))

    def test_avvisi_preesistenti_non_sono_piu_ignorabili(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodes, state = test_house.QuickChecksTest().make(tmp, "uno\n", "due\n", lint="echo a.js:1: avviso; exit 1")  # l'avviso cita il file toccato: blocca
            state["baseline_checks"] = {"lint": False}
            said = []
            with mock.patch.object(orch.visual_office, "emit", side_effect=lambda *a, **k: said.append(a[2])):
                out = nodes.quick_checks(state, Path(state["worktree"]))
        self.assertIn("vanno corretti lo stesso", out)
        self.assertFalse(any("non bloccano il lavoro" in t for t in said))


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
