#!/usr/bin/env python3
"""Test per la funzione background_argv di start_house.py."""

import argparse
import unittest

import start_house


class TestBackgroundArgv(unittest.TestCase):
    """Test per la funzione background_argv."""

    def test_task_and_project_path(self):
        """Con task e project_path la lista contiene --project-path e --task."""
        args = argparse.Namespace(
            project_path="/home/user/progetto",
            task="Aggiungi export CSV",
            thread_id=None,
            claude=None,
            claude_ruoli="*",
            free=False,
            ricerca=False,
            sviluppo=False,
            claude_login=False,
            clean=False,
            sfondo=False,
        )
        argv = start_house.background_argv(args)
        self.assertIn("--project-path", argv)
        self.assertIn("/home/user/progetto", argv)
        self.assertIn("--task", argv)
        self.assertIn("Aggiungi export CSV", argv)

    def test_free_and_sviluppo(self):
        """Con free e sviluppo la lista contiene --free e --sviluppo."""
        args = argparse.Namespace(
            project_path="/home/user/progetto",
            task="Task",
            thread_id=None,
            claude=None,
            claude_ruoli="*",
            free=True,
            ricerca=False,
            sviluppo=True,
            claude_login=False,
            clean=False,
            sfondo=False,
        )
        argv = start_house.background_argv(args)
        self.assertIn("--free", argv)
        self.assertIn("--sviluppo", argv)

    def test_never_contains_sfondo(self):
        """La lista non contiene mai --sfondo."""
        args = argparse.Namespace(
            project_path="/home/user/progetto",
            task="Task",
            thread_id=None,
            claude=None,
            claude_ruoli="*",
            free=False,
            ricerca=False,
            sviluppo=False,
            claude_login=False,
            clean=False,
            sfondo=True,
        )
        argv = start_house.background_argv(args)
        self.assertNotIn("--sfondo", argv)

    def test_claude_and_claude_ruoli(self):
        """Con claude="opus" e claude_ruoli="Developer_Agent" contiene --claude e --claude-ruoli."""
        args = argparse.Namespace(
            project_path="/home/user/progetto",
            task="Task",
            thread_id=None,
            claude="opus",
            claude_ruoli="Developer_Agent",
            free=False,
            ricerca=False,
            sviluppo=False,
            claude_login=False,
            clean=False,
            sfondo=False,
        )
        argv = start_house.background_argv(args)
        self.assertIn("--claude", argv)
        self.assertIn("opus", argv)
        self.assertIn("--claude-ruoli", argv)
        self.assertIn("Developer_Agent", argv)


if __name__ == "__main__":
    unittest.main()
