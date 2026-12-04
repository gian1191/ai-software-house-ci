"""HouseNodes lavora su una copia dei prompt: il config non cambia e lo stile telegrafico non si raddoppia."""
import tempfile
import unittest
from pathlib import Path

import orchestrator

RIGA = "Stile: risposte telegrafiche"


def config():
    cfg = orchestrator.load_config(Path(tempfile.gettempdir()))
    cfg["memory"]["enabled"] = False
    cfg["models"]["terse_output"] = True
    return cfg


class TestPromptAgentiCopia(unittest.TestCase):
    def test_due_nodi_sullo_stesso_config_non_raddoppiano_lo_stile(self):
        cfg = config()
        orchestrator.HouseNodes(cfg)
        secondo = orchestrator.HouseNodes(cfg)
        for ruolo in ("Product_Manager", "Context_Builder", "Developer_Agent", "QA_Agent"):
            self.assertEqual(secondo.prompts[ruolo].count(RIGA), 1, ruolo)

    def test_il_config_resta_com_era(self):
        cfg = config()
        prima = cfg["agents"]["Developer_Agent"]
        orchestrator.HouseNodes(cfg)
        self.assertEqual(cfg["agents"]["Developer_Agent"], prima)


if __name__ == "__main__":
    unittest.main()
