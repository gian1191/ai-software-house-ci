"""Test per verificare che mypy non segnali errori su tools/sanitize.py."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path


class TestSanitizeTipi(unittest.TestCase):
    """Verifica che il type checking passi su tools/sanitize.py."""

    def test_mypy_sanitize(self):
        """Esegue mypy su tools/sanitize.py e controlla l'assenza dell'errore alla riga 209."""
        # Verifica che mypy sia disponibile
        if not shutil.which("mypy"):
            # Prova anche via modulo python
            try:
                subprocess.run(
                    [sys.executable, "-m", "mypy", "--version"],
                    capture_output=True,
                    check=True,
                )
            except (subprocess.CalledProcessError, FileNotFoundError):
                self.skipTest("mypy non installato")

        project_root = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "mypy",
                "--ignore-missing-imports",
                "--no-error-summary",
                "tools/sanitize.py",
            ],
            cwd=project_root,
            capture_output=True,
            text=True,
        )

        output = result.stdout + result.stderr
        errors = [line for line in output.splitlines() if "sanitize.py" in line and "error:" in line]
        self.assertEqual(errors, [], f"mypy segnala errori in sanitize.py:\n{output}")


if __name__ == "__main__":
    unittest.main()
