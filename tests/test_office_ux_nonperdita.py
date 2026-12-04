"""Test di non-regressione UX per templates/office/index.html.

Verifica che tutti gli ID e gli script essenziali siano presenti nel template.
Questo test funge da guardia per i futuri ordini UX.
"""
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "templates" / "office" / "index.html"

IDS = [
    "versione", "traduttore", "dot", "conn", "room-count", "status-filter",
    "search", "auto", "claude-room", "tiles", "tiles-empty", "project",
    "session", "status", "cycle", "pr", "log-txt", "log-raw", "task",
    "stats", "map", "room-pm", "room-dev", "room-test", "room-qa",
    "room-squadra", "desk-planner", "desk-researcher", "desk-skeptic",
    "desk-synthesizer", "desk-ricercatore", "desk-pm", "desk-dev",
    "desk-test", "desk-sonar", "desk-hacker", "desk-qa", "qa-screen",
    "shot", "noshot", "shot-info", "avatars", "cards", "tab-feed",
    "show-llm", "feed", "tab-orders", "orders", "orders-empty",
    "tab-files", "files", "files-empty", "tab-claude", "claude",
    "publish-lock", "publish-queue", "publish-commits", "claude-empty"
]

SCRIPTS = [
    "diagnosi.js", "traduttore.js", "fumetto.js", "office.js",
    "rilancia_pulsante.js", "rilancia_scheda.js", "sala_pagine.js",
    "claude_sala.js", "fila_casa.js"
]


class TestOfficeUXNonPerdita(unittest.TestCase):
    """Verifica la presenza di tutti gli elementi critici nel template office."""

    def setUp(self):
        """Legge il template una sola volta per tutti i test."""
        self.assertTrue(TEMPLATE_PATH.exists(), f"Template non trovato: {TEMPLATE_PATH}")
        self.content = TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_tutti_gli_id_presenti(self):
        """Ogni ID della lista deve comparire come id="<id>" nel template."""
        for id_ in IDS:
            with self.subTest(id=id_):
                self.assertIn(
                    f'id="{id_}"',
                    self.content,
                    f'Manca id="{id_}"'
                )

    def test_tutti_gli_script_presenti(self):
        """Ogni script della lista deve essere incluso nel template."""
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.assertIn(
                    script,
                    self.content,
                    f"Manca script {script}"
                )


if __name__ == "__main__":
    unittest.main()
