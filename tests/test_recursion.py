#!/usr/bin/env python3
"""Test per validare la configurazione della ricorsione e la gestione di GraphRecursionError."""

import json
import unittest
from pathlib import Path

import orchestrator


class RecursionConfigTest(unittest.TestCase):
    """Test per la configurazione del recursion_limit."""

    def test_defaults_recursion_limit_is_60(self):
        """DEFAULTS['workflow']['recursion_limit'] deve essere 60."""
        self.assertEqual(
            orchestrator.DEFAULTS["workflow"]["recursion_limit"],
            60,
            "Il recursion_limit di default deve essere 60",
        )

    def test_graph_recursion_error_available_in_orchestrator(self):
        """Il modulo orchestrator deve esporre GraphRecursionError."""
        self.assertTrue(
            hasattr(orchestrator, "GraphRecursionError"),
            "orchestrator deve avere l'attributo GraphRecursionError",
        )

    def test_house_config_example_recursion_limit_is_60(self):
        """house-config.example.json deve avere workflow.recursion_limit == 60."""
        config_path = Path(__file__).parent.parent / "house-config.example.json"
        self.assertTrue(config_path.exists(), f"File non trovato: {config_path}")
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        self.assertEqual(
            config["workflow"]["recursion_limit"],
            60,
            "house-config.example.json deve avere workflow.recursion_limit == 60",
        )

    def test_orchestrator_handles_graph_recursion_error(self):
        """orchestrator.py deve contenere la gestione di GraphRecursionError."""
        orchestrator_path = Path(__file__).parent.parent / "orchestrator.py"
        self.assertTrue(orchestrator_path.exists(), f"File non trovato: {orchestrator_path}")
        text = orchestrator_path.read_text(encoding="utf-8")
        self.assertIn(
            "except GraphRecursionError",
            text,
            "orchestrator.py deve contenere 'except GraphRecursionError'",
        )


if __name__ == "__main__":
    unittest.main()
