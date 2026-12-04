"""Test per verificare il prompt del QA_Agent dopo la modifica per il feedback in italiano."""

import unittest
import tempfile
import shutil
import sys
from pathlib import Path
from unittest import mock

# Aggiungi la radice del progetto al path per importare orchestrator
sys.path.insert(0, str(Path(__file__).parent.parent))

from orchestrator import load_config, HouseNodes


class TestOrchestratorQAPrompt(unittest.TestCase):
    """Test che verifica il prompt del QA_Agent."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        # Crea un house-config.json minimo con i prompt necessari
        config_content = {
            "project": {
                "name": "TestProject",
                "description": "Progetto di test",
                "language": "it",
                "path": str(self.tmp)
            },
            "agents": {
                "Product_Manager": "Sei il Product Manager.",
                "Context_Builder": "Sei il Context Builder.",
                "Developer_Agent": "Sei lo sviluppatore senior.",
                "QA_Agent": (
                    "Sei il QA. Verifica il lavoro e rispondi con JSON.\n"
                    '{"approved": true|false, "feedback": "cosa correggere, oppure cosa hai verificato"}. '
                    "Il feedback va scritto sempre e solo in italiano, in una o due frasi, senza ragionare ad alta voce in inglese."
                ),
            },
            "models": {
                "Product_Manager": {"provider": "free", "model": "test"},
                "Context_Builder": {"provider": "free", "model": "test"},
                "Developer_Agent": {"provider": "free", "model": "test"},
                "QA_Agent": {"provider": "free", "model": "test"},
                "Researcher": {"provider": "free", "model": "test"},
            },
            "github": {"enabled": False},
            "workflow": {"apply_patches": False, "qa_checklist": True},
            "mobile": {"enabled": False},
            "tests": {"command": "echo", "timeout": 30},
            "skills": {"enabled": False},
            "memory": {"enabled": False},
        }
        import json
        (self.tmp / "house-config.json").write_text(json.dumps(config_content))
        self.config = load_config(self.tmp)
        self.nodes = HouseNodes(self.config)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_qa_prompt_contains_italian_feedback_instruction(self):
        """Verifica che il prompt del QA contenga l'istruzione per il feedback in italiano."""
        qa_prompt = self.nodes.prompts["QA_Agent"]
        self.assertIn(
            "Il feedback va scritto sempre e solo in italiano",
            qa_prompt,
            "Il prompt QA deve richiedere il feedback in italiano"
        )
        self.assertIn(
            "in una o due frasi",
            qa_prompt,
            "Il prompt QA deve specificare la lunghezza del feedback"
        )
        self.assertIn(
            "senza ragionare ad alta voce in inglese",
            qa_prompt,
            "Il prompt QA deve vietare ragionamenti in inglese"
        )

    def test_qa_prompt_contains_json_format(self):
        """Verifica che il prompt del QA contenga il formato JSON corretto."""
        qa_prompt = self.nodes.prompts["QA_Agent"]
        self.assertIn(
            '{"approved": true|false, "feedback": "cosa correggere, oppure cosa hai verificato"}.',
            qa_prompt,
            "Il prompt QA deve contenere il formato JSON di risposta"
        )

    def test_qa_prompt_structure(self):
        """Verifica la struttura generale del prompt del QA."""
        qa_prompt = self.nodes.prompts["QA_Agent"]
        # Il prompt deve contenere le istruzioni base
        self.assertIn("Sei il QA", qa_prompt)
        self.assertIn("verifica", qa_prompt.lower())
        self.assertIn("JSON", qa_prompt.upper())

    @mock.patch("orchestrator.call_free_model")
    def test_qa_agent_returns_italian_feedback(self, mock_call_free_model):
        """Verifica che il QA_Agent restituisca feedback in italiano (mock della chiamata LLM)."""
        # Simula una risposta del modello con feedback in italiano
        mock_call_free_model.return_value = (
            '{"approved": false, "feedback": "Manca la gestione degli errori nel file main.py"}'
        )

        from orchestrator import HouseState
        state: HouseState = {
            "task": "Aggiungi gestione errori",
            "dev_task": "Implementa try/except in main.py",
            "worktree": str(self.tmp),
            "base_sha": "abc123",
            "head_sha": "def456",
            "test_report": {"passed": True, "output": ""},
            "sonar_report": {"passed": True},
            "cycle": 1,
            "session_errors": [],
            "lessons_given": [],
        }

        # Chiama il metodo qa (usa mock per evitare chiamate reali)
        with mock.patch.object(self.nodes, "ask", return_value=mock_call_free_model.return_value):
            with mock.patch("orchestrator.workspace.review_diff", return_value="diff di test"):
                result = self.nodes.qa(state)

        # Verifica che il feedback sia in italiano (non contenga parole inglesi tipiche di ragionamento)
        feedback = result.get("feedback", "")
        self.assertFalse(
            any(word in feedback.lower() for word in ["reasoning", "thinking", "analysis", "i think", "i believe"]),
            f"Il feedback non deve contenere ragionamenti in inglese: {feedback}"
        )
        # Verifica che il formato JSON sia stato parsato correttamente
        self.assertIn("approved", result)
        self.assertIsInstance(result["approved"], bool)


if __name__ == "__main__":
    unittest.main()
