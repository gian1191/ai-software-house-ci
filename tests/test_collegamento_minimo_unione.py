import subprocess
import tempfile
import unittest
from pathlib import Path

FOGLIO = ".claude/collegamento-minimo.txt"
REGOLA = f"{FOGLIO} merge=union"


def git(cartella, *argomenti):
    return subprocess.run(
        ["git", "-c", "user.name=prova", "-c", "user.email=prova@example.com", "-c", "commit.gpgsign=false", *argomenti],
        cwd=cartella, capture_output=True, text=True,
    )


def unisci_due_rami(attributi):
    """Crea un progetto vero in una cartella temporanea: due rami aggiungono una riga diversa in fondo al foglio.

    Ritorna (esito dell'unione, testo del foglio dopo l'unione)."""
    with tempfile.TemporaryDirectory() as tmp:
        cartella = Path(tmp)
        git(cartella, "init", "-q", "-b", "base")
        foglio = cartella / FOGLIO
        foglio.parent.mkdir(parents=True)
        foglio.write_text("tools/uno.py\n", encoding="utf-8")
        if attributi is not None:
            (cartella / ".gitattributes").write_text(attributi, encoding="utf-8")
        git(cartella, "add", "-A")
        git(cartella, "commit", "-q", "-m", "base")
        for ramo, riga in (("lavoro-a", "tools/due.py"), ("lavoro-b", "tools/tre.py")):
            git(cartella, "checkout", "-q", "-b", ramo, "base")
            with foglio.open("a", encoding="utf-8") as f:
                f.write(riga + "\n")
            git(cartella, "commit", "-q", "-am", ramo)
        git(cartella, "checkout", "-q", "lavoro-a")
        esito = git(cartella, "merge", "--no-edit", "lavoro-b")
        return esito, foglio.read_text(encoding="utf-8")


class TestCollegamentoMinimoUnione(unittest.TestCase):
    def test_due_rami_con_righe_diverse_si_uniscono_senza_conflitto(self):
        esito, testo = unisci_due_rami(REGOLA + "\n")
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        for riga in ("tools/uno.py", "tools/due.py", "tools/tre.py"):
            self.assertIn(riga, testo.splitlines())
        self.assertNotIn("<<<<<<<", testo)

    def test_senza_la_regola_le_due_righe_vanno_in_conflitto(self):
        esito, _ = unisci_due_rami(None)
        self.assertNotEqual(esito.returncode, 0)

    def test_con_una_regola_senza_la_riga_del_foglio_va_in_conflitto(self):
        esito, _ = unisci_due_rami("*.md merge=union\n")
        self.assertNotEqual(esito.returncode, 0)


if __name__ == "__main__":
    unittest.main()
