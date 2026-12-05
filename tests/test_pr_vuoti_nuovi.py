import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import pr_vuoti_nuovi


def git(cartella, *argomenti):
    base = ["git", "-C", cartella, "-c", "user.name=p", "-c", "user.email=p@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run([*base, *argomenti], check=True, capture_output=True)


class TestPrVuotiNuovi(unittest.TestCase):
    def test_trova_solo_i_file_nuovi_vuoti_con_git_vero(self):
        with tempfile.TemporaryDirectory() as cartella:
            git(cartella, "init", "-q")
            Path(cartella, "base.txt").write_text("a", encoding="utf-8")
            git(cartella, "add", ".")
            git(cartella, "commit", "-qm", "base")
            git(cartella, "update-ref", "refs/remotes/origin/main", "HEAD")
            git(cartella, "checkout", "-qb", "ai/prova")
            Path(cartella, "vuoto.txt").write_text("  \n", encoding="utf-8")
            Path(cartella, "pieno.txt").write_text("b", encoding="utf-8")
            Path(cartella, "__init__.py").write_text("", encoding="utf-8")
            git(cartella, "add", ".")
            git(cartella, "commit", "-qm", "prova")
            self.assertEqual(["vuoto.txt"], pr_vuoti_nuovi.file_vuoti_nuovi(cartella, "prova"))

    def test_tema_pericoloso_non_arriva_a_git(self):
        self.assertEqual([], pr_vuoti_nuovi.file_vuoti_nuovi(".", "-x"))

    def test_frase(self):
        self.assertIn("a.txt", pr_vuoti_nuovi.feedback(["a.txt"]))

    def test_nessun_file_nuovo_restituisce_lista_vuota(self):
        """Se il ramo non aggiunge file nuovi (diff vuoto) torna lista vuota (riga 21)."""
        with tempfile.TemporaryDirectory() as cartella:
            git(cartella, "init", "-q")
            Path(cartella, "base.txt").write_text("a", encoding="utf-8")
            git(cartella, "add", ".")
            git(cartella, "commit", "-qm", "base")
            git(cartella, "update-ref", "refs/remotes/origin/main", "HEAD")
            git(cartella, "checkout", "-qb", "ai/prova")
            # Nessun nuovo file, nessun commit in più
            self.assertEqual([], pr_vuoti_nuovi.file_vuoti_nuovi(cartella, "prova"))
