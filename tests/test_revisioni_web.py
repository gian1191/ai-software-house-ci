import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import revisioni_web


def git(cartella, *args):
    return subprocess.run(
        ["git", *args],
        cwd=cartella,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )


class TestRevisioniWeb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)

        # Crea repository «origine»
        origine = base / "origine"
        origine.mkdir()
        git(origine, "init", "-b", "main")
        git(origine, "config", "user.email", "test@example.com")
        git(origine, "config", "user.name", "Test User")
        (origine / "a.txt").write_text("a\n")
        git(origine, "add", "a.txt")
        git(origine, "commit", "-m", "base")

        # Clone in «copia»
        copia = base / "copia"
        git(origine, "clone", ".", str(copia))
        git(copia, "config", "user.email", "test@example.com")
        git(copia, "config", "user.name", "Test User")

        self.root = copia
        self.origine = origine

    def tearDown(self):
        self.tmp.cleanup()

    def _crea_ramo_con_commit(self, nome_ramo, messaggio, file_contenuti):
        """Crea un ramo ai/<nome> da main, aggiunge file, committa."""
        git(self.root, "checkout", "-b", f"ai/{nome_ramo}", "origin/main")
        for nome_file, contenuto in file_contenuti.items():
            (self.root / nome_file).write_text(contenuto)
            git(self.root, "add", nome_file)
        git(self.root, "commit", "-m", messaggio)
        git(self.root, "checkout", "main")

    def test_lavori_in_attesa_ramo_con_due_file(self):
        """Ramo ai/prova con commit che aggiunge b.txt e c.txt → appare nell'elenco."""
        self._crea_ramo_con_commit(
            "prova",
            "Cambia due cose",
            {"b.txt": "b\n", "c.txt": "c\n"},
        )
        lavori = revisioni_web.lavori_in_attesa(self.root)
        self.assertEqual(len(lavori), 1)
        lavoro = lavori[0]
        self.assertEqual(lavoro["tema"], "prova")
        self.assertTrue(lavoro["riga"].startswith("Cambia 2 file: "))
        self.assertIn("Cambia due cose", lavoro["riga"])

    def test_lavori_in_attesa_ramo_senza_nuovi_commit_non_appare(self):
        """Ramo ai/gia creato da main senza commit nuovi → NON compare."""
        git(self.root, "checkout", "-b", "ai/gia", "origin/main")
        git(self.root, "checkout", "main")
        lavori = revisioni_web.lavori_in_attesa(self.root)
        temi = [l["tema"] for l in lavori]
        self.assertNotIn("gia", temi)

    def test_conferma_crea_file_ok_e_svuota_elenco(self):
        """conferma(root, 'prova') → True, crea prova.ok (size 0), elenco vuoto dopo."""
        self._crea_ramo_con_commit(
            "prova",
            "Cambia due cose",
            {"b.txt": "b\n", "c.txt": "c\n"},
        )
        ok = revisioni_web.conferma(self.root, "prova")
        self.assertTrue(ok)

        ok_file = Path(self.root) / "runs" / "revisioni" / "prova.ok"
        self.assertTrue(ok_file.exists())
        self.assertEqual(ok_file.stat().st_size, 0)

        lavori = revisioni_web.lavori_in_attesa(self.root)
        self.assertEqual(len(lavori), 0)

    def test_conferma_temi_non_validi_ritorna_false(self):
        """conferma con temi non validi → False, nessuna cartella runs/revisioni."""
        # Prepara un ramo valido per avere contesto
        self._crea_ramo_con_commit(
            "prova",
            "Cambia due cose",
            {"b.txt": "b\n"},
        )

        for tema_non_valido in ("../x", "a b", "", "nonesiste"):
            ok = revisioni_web.conferma(self.root, tema_non_valido)
            self.assertFalse(ok)

        runs_dir = Path(self.root) / "runs" / "revisioni"
        self.assertFalse(runs_dir.exists())

    def test_lavori_in_attesa_ignora_se_ok_gia_esiste(self):
        """Se runs/revisioni/prova.ok esiste già, il lavoro non compare nell'elenco."""
        self._crea_ramo_con_commit(
            "prova",
            "Cambia due cose",
            {"b.txt": "b\n", "c.txt": "c\n"},
        )
        # Crea il file .ok manualmente
        ok_dir = Path(self.root) / "runs" / "revisioni"
        ok_dir.mkdir(parents=True, exist_ok=True)
        (ok_dir / "prova.ok").touch()

        lavori = revisioni_web.lavori_in_attesa(self.root)
        temi = [l["tema"] for l in lavori]
        self.assertNotIn("prova", temi)
