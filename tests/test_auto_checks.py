import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import workspace


def project(tmp: str, files: dict) -> Path:
    root = Path(tmp)
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


class AutoCheckTest(unittest.TestCase):
    def test_python_uses_ruff_and_mypy_without_writing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"app.py": "x = 1\n"})
            for name, tool in (("lint", "ruff"), ("typecheck", "mypy")):
                auto = workspace.auto_check(root, name)
                self.assertEqual(auto["tool"], tool)
            self.assertEqual([p.name for p in root.iterdir()], ["app.py"])

    def test_ruff_finds_real_errors_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"ok.py": "import os\nx=1\n"})
            self.assertTrue(workspace.run_tests(root, workspace.auto_check(root, "lint")["command"])["passed"])
            (root / "bad.py").write_text("print(nome_inesistente)\n")
            self.assertFalse(workspace.run_tests(root, workspace.auto_check(root, "lint")["command"])["passed"])

    def test_missing_tool_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"app.py": "x = 1\n"})
            with mock.patch("importlib.util.find_spec", return_value=None):
                self.assertEqual(workspace.auto_check(root, "lint"), {"missing": "ruff"})

    def test_js_needs_installed_tool_and_unknown_project_has_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"package.json": "{}"})
            self.assertEqual(workspace.auto_check(root, "lint"), {"missing": "eslint"})
            bin_dir = root / "node_modules" / ".bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "eslint").write_text("")
            self.assertIn("--no-config-lookup", workspace.auto_check(root, "lint")["command"])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(workspace.auto_check(Path(tmp), "lint"), {"missing": None})


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
