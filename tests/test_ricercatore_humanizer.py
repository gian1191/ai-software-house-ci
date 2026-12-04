import types
import unittest
from pathlib import Path
from unittest import mock

import orchestrator
from tools import skills

ROOT = Path(__file__).resolve().parent.parent


class TestRicercatoreHumanizer(unittest.TestCase):
    def test_il_ricercatore_riceve_humanizer_anche_senza_parole_di_testo(self):
        finto = types.SimpleNamespace(
            skills=skills.load([ROOT / "skills"]),
            config={"skills": {"k": 3, "max_chars": 6000, "max_distance": 1.3},
                    "project": {"description": ""}, "memory": {"enabled": False}})
        with mock.patch.object(orchestrator.visual_office, "emit") as emit:
            orchestrator.HouseNodes.skills_for(finto, orchestrator.RESEARCHER, "Vedi i video del canale X rapporto")
        self.assertIn("humanizer", emit.call_args.kwargs["skills"])


if __name__ == "__main__":
    unittest.main()
