import types
import unittest
from typing import cast
from pathlib import Path
from unittest import mock

import orchestrator
from tools import skills

ROOT = Path(__file__).resolve().parent.parent


def _skill_scelte(task: str) -> list[str]:
    finto = types.SimpleNamespace(
        skills=skills.load([ROOT / "skills"]),
        config={"skills": {"k": 3, "max_chars": 6000, "max_distance": 1.3},
                "project": {"description": ""}, "memory": {"enabled": False}})
    with mock.patch.object(orchestrator.visual_office, "emit") as emit:
        orchestrator.HouseNodes.skills_for(cast(orchestrator.HouseNodes, finto), orchestrator.DEV, task)
    return list(emit.call_args.kwargs["skills"]) if emit.called else []


class TestSkillSoloFrontend(unittest.TestCase):
    def test_task_python_senza_skill_di_interfaccia(self):
        scelte = _skill_scelte("Crea tools/pulizia_superate_sessioni.py con la funzione che sposta le sessioni nel cestino, "
                               "più tests/test_pulizia_superate_sessioni.py. Stile pulito, tipi corretti.")
        self.assertFalse(set(scelte) & orchestrator.SKILLS_SOLO_FRONTEND, scelte)

    def test_elenco_comprende_le_skill_di_design(self):
        for nome in ("impeccable-completa", "taste-frontend", "frontend-ordine-di-lavoro"):
            self.assertIn(nome, orchestrator.SKILLS_SOLO_FRONTEND)

    def test_task_di_interfaccia_le_puo_ricevere(self):
        scelte = _skill_scelte("Rifai la landing page del sito con una nuova interfaccia curata")
        self.assertTrue(set(scelte) & orchestrator.SKILLS_SOLO_FRONTEND, scelte)


if __name__ == "__main__":
    unittest.main()
