import tempfile
import unittest
from pathlib import Path

from tools import rimetti_in_fila

INT = "o: finito 2026-11-21 10:00 ⛔ Interrotta: FileNotFoundError: /runs/x/worktree"
FILA = "# Fila\n# --- sezione\na.txt\nb.txt\n"


class RimettiInFilaTest(unittest.TestCase):
    def prova(self, stato, fila=FILA, nome="o"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ps, pf = Path(tmp.name, "stato"), Path(tmp.name, "fila")
        ps.write_text("\n".join(stato) + "\n", encoding="utf-8")
        pf.write_text(fila, encoding="utf-8")
        esito = rimetti_in_fila.rimetti(nome, "x/o.txt", ps, pf)
        return esito, pf.read_text(encoding="utf-8")

    def test_inserisce(self):
        esito, fila = self.prova(["o: avviato 1", INT])
        self.assertIn("Ordine o", esito)
        self.assertEqual(fila.splitlines(), ["# Fila", "# --- sezione", "x/o.txt", "a.txt", "b.txt"])

    def test_niente_doppioni(self):
        esito, fila = self.prova([INT], fila=FILA + "x/o.txt\n")
        self.assertIsNotNone(esito)
        self.assertEqual(fila.count("x/o.txt"), 1)

    def test_approvato(self):
        esito, fila = self.prova([INT, "o: finito 2 ✅ ok"])
        self.assertIsNone(esito)
        self.assertEqual(fila, FILA)

    def test_gia_due_volte(self):
        self.assertIsNone(self.prova([INT, "o: avviato 2", INT])[0])

    def test_in_corso(self):
        self.assertIsNone(self.prova([INT, "o: avviato 2"])[0])

    def test_percorso_fuori_dalla_cartella_rifiutato(self):
        self.assertEqual(rimetti_in_fila.principale(["o", "x", "/etc/passwd", "/tmp/f"]), 1)


if __name__ == "__main__":
    unittest.main()
