"""Test per tools.static_lookup.trova_statico."""

import tempfile
import unittest
from pathlib import Path

from tools.static_lookup import trova_statico


class TestTrovaStatico(unittest.TestCase):
    def test_file_in_sottocartella_trovato_con_chiave(self):
        """Un file in una sottocartella viene trovato con la chiave 'sub/a.js'."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "sub"
            sub.mkdir()
            target = sub / "a.js"
            target.write_text("console.log('hello');")

            risultato = trova_statico(root, "sub/a.js")

            self.assertIsNotNone(risultato)
            self.assertEqual(risultato, target)

    def test_percorso_traversale_parent_restituisce_none(self):
        """'../fuori.txt' dà None (path traversal bloccato)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok.txt").write_text("ok")

            risultato = trova_statico(root, "../fuori.txt")

            self.assertIsNone(risultato)

    def test_percorso_assoluto_restituisce_none(self):
        """'/etc/passwd' dà None (percorso assoluto bloccato)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok.txt").write_text("ok")

            risultato = trova_statico(root, "/etc/passwd")

            self.assertIsNone(risultato)

    def test_cartella_invece_di_file_restituisce_none(self):
        """Una cartella (non file) dà None."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "subdir"
            sub.mkdir()

            risultato = trova_statico(root, "subdir")

            self.assertIsNone(risultato)

    def test_nome_inesistente_restituisce_none(self):
        """Un nome inesistente dà None."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "esistente.txt").write_text("ok")

            risultato = trova_statico(root, "inesistente.txt")

            self.assertIsNone(risultato)

    def test_symlink_viene_scartato(self):
        """I link simbolici vengono ignorati."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "reale.txt"
            target.write_text("reale")
            link = root / "link.txt"
            link.symlink_to(target)

            risultato = trova_statico(root, "link.txt")

            self.assertIsNone(risultato)

    def test_cartella_inesistente_restituisce_none(self):
        """Se la cartella radice non esiste, restituisce None."""
        inesistente = Path("/percorso/che/non/esiste")
        risultato = trova_statico(inesistente, "qualcosa.txt")
        self.assertIsNone(risultato)


if __name__ == "__main__":
    unittest.main()
