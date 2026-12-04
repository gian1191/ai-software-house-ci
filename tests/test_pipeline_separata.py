import tempfile
import unittest
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

import orchestrator as orch


class PipelineSeparataTests(unittest.TestCase):
    def config(self, separata: bool) -> dict:
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["workflow"]["pipeline_separata"] = separata
        return config

    def test_il_grafo_si_compila_con_e_senza_pipeline_separata(self):
        for separata in (False, True):
            with self.subTest(separata=separata):
                app = orch.build_graph(self.config(separata)).compile(checkpointer=MemorySaver())
                nodi = set(app.get_graph().nodes)
                self.assertIn(orch.RELEASE, nodi)
                self.assertIn(orch.SONAR, nodi)

    def test_rilascio_spento_non_pubblica(self):
        nodes = orch.HouseNodes(self.config(True))
        nodes.publish = False
        risultato = nodes.release({})
        self.assertEqual(risultato["conversation"][0]["agent"], orch.RELEASE)
        self.assertIn("spento", risultato["conversation"][0]["content"])


if __name__ == "__main__":
    unittest.main()
