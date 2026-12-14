import importlib.util
import os
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SPEC = importlib.util.spec_from_file_location(
    "revisione_protetta",
    os.path.join(_ROOT, "tools", "hooks", "revisione_protetta.py"),
)
assert _SPEC is not None
revisione_protetta = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(revisione_protetta)

BLOCCO = ("blocca", "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>.")


class TestHookRevisioneProtetta(unittest.TestCase):
    def test_edit_runs_revisioni(self):
        self.assertEqual(revisione_protetta.decidi("Edit", "runs/revisioni/x.json", ""), BLOCCO)

    def test_write_config_key(self):
        self.assertEqual(revisione_protetta.decidi("Write", "~/.config/ai-house/revisore.key", ""), BLOCCO)

    def test_read_chiave_bloccata(self):  # B03: la chiave non si legge neppure
        self.assertEqual(revisione_protetta.decidi("Read", "/Users/x/.config/ai-house/revisore.key", ""), BLOCCO)
        self.assertIsNone(revisione_protetta.decidi("Read", "runs/revisioni/tema.json", ""))

    def test_edit_altro(self):
        self.assertIsNone(revisione_protetta.decidi("Edit", "tools/altro.py", ""))

    def test_bash_echo_runs(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "echo ok > runs/revisioni/x.ok"), BLOCCO)

    def test_bash_cat_key(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "cat ~/.config/ai-house/revisore.key"), BLOCCO)

    def test_bash_revisore_python(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", "python -m tools.revisore prova"))

    def test_bash_revisore_venv(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", ".venv/bin/python -m tools.revisore prova"))

    def test_bash_revisore_poi_echo(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "python -m tools.revisore prova; echo > runs/revisioni/prova.ok"), BLOCCO)

    def test_bash_ls_runs(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", "ls runs"))

    def test_da_evento_edit(self):
        ev = {"tool_name": "Edit", "tool_input": {"file_path": "runs/revisioni/x.json"}}
        self.assertEqual(revisione_protetta.da_evento(ev), BLOCCO)

    def test_da_evento_bash(self):
        ev = {"tool_name": "Bash", "tool_input": {"command": "ls runs"}}
        self.assertIsNone(revisione_protetta.da_evento(ev))


if __name__ == "__main__":
    unittest.main()
