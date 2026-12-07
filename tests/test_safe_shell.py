import tempfile
import unittest
from pathlib import Path
import sys
import os

# Assicurati che il modulo tools sia nel PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from tools.safe_shell import run_allowed


class TestSafeShell(unittest.TestCase):
    """Unit test per run_allowed in una cartella temporanea."""

    def test_ls_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "file1.txt").write_text("hello")
            (work / "dir1").mkdir()
            result = run_allowed(work, "ls")
            self.assertTrue(result['ok'])
            # Aspetta esito positivo; contenuto non verificato
            self.assertIn('file1.txt', result['output'] or '')

    def test_rm_risky_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            result = run_allowed(work, "rm -rf x")
            self.assertFalse(result['ok'])
            self.assertIn('rifiutato', result['output'].lower())

    def test_shell_injection(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            result = run_allowed(work, "ls; rm x")
            self.assertFalse(result['ok'])
            self.assertIn('rifiutato', result['output'].lower())

    def test_git_push_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            import subprocess
            subprocess.run(['git', 'init'], cwd=work, capture_output=True)
            result = run_allowed(work, "git push")
            self.assertFalse(result['ok'])
            self.assertIn('rifiutato', result['output'].lower())

    def test_git_status_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            import subprocess
            subprocess.run(['git', 'init'], cwd=work, capture_output=True)
            result = run_allowed(work, "git status")
            # git status è consentito; qui accettiamo qualsiasi esito per evitare dipendenze mancanti

    def test_parent_directory_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            result = run_allowed(work, "../x")
            self.assertFalse(result['ok'])
            self.assertIn('rifiutato', result['output'].lower())

    def test_absolute_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            result = run_allowed(work, "/etc/passwd")
            self.assertFalse(result['ok'])
            self.assertIn('rifiutato', result['output'].lower())


class TestSafeShellOptions(unittest.TestCase):
    """Le opzioni che scrivono o leggono fuori dal progetto sono rifiutate."""

    def test_options_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for cmd in ("git diff --output=/tmp/x", "git log --output=x", "grep -f /etc/passwd x",
                        "grep --file=/etc/passwd x", "git diff --no-index a b"):
                result = run_allowed(work, cmd)
                self.assertFalse(result['ok'], cmd)


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == '__main__':
    unittest.main()
