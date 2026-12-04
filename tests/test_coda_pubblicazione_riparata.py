"""Test per verificare che tools.coda_pubblicazione sia importabile e filtra_coda funzioni."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import tools.coda_pubblicazione as cp
import tools.percorsi as percorsi
import tools.percorsi_ordini as percorsi_ordini


class TestCodaPubblicazioneRiparata(unittest.TestCase):
    def test_import_coda_pubblicazione(self):
        """Verifica che import tools.coda_pubblicazione non sollevi ImportError."""
        self.assertTrue(hasattr(cp, "filtra_coda"))

    def test_percorsi_cartella_ordini_con_tmp(self):
        """tools.percorsi.cartella_ordini(tmp) restituisce tmp/<cartella ordini> identico a percorsi_ordini."""
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            risultato = percorsi.cartella_ordini(tmp)
            atteso = percorsi_ordini.cartella_ordini(tmp)
            self.assertEqual(risultato, atteso)

    def test_percorsi_cartella_ordini_senza_argomento(self):
        """tools.percorsi.cartella_ordini() senza argomento restituisce un Path."""
        risultato = percorsi.cartella_ordini()
        self.assertIsInstance(risultato, Path)

    def test_filtra_coda_con_stati_e_da_rivedere(self):
        """filtra_coda filtra correttamente PR merged, closed, open e da rivedere."""
        with tempfile.TemporaryDirectory() as d:
            da_rivedere = Path(d) / "pr-da-rivedere.txt"
            da_rivedere.write_text("pr-3", encoding="utf-8")

            def finto(pr: int) -> str:
                if pr == 1:
                    return "MERGED"
                if pr == 2:
                    return "CLOSED"
                if pr == 3:
                    return "OPEN"
                return "OPEN"

            coda = ["pr-1", "pr-2", "pr-3", "doc-tutto"]
            da_pubblicare, ferme = cp.filtra_coda(coda, finto, percorso_da_rivedere=da_rivedere)

            self.assertEqual(da_pubblicare, ["doc-tutto"])
            self.assertEqual(ferme, ["pr-1", "pr-2", "pr-3"])

    def test_filtra_coda_vuota(self):
        """filtra_coda con coda vuota restituisce ([], [])."""
        def finto(pr: int) -> str:
            return "OPEN"

        da_pubblicare, ferme = cp.filtra_coda([], finto)
        self.assertEqual(da_pubblicare, [])
        self.assertEqual(ferme, [])


if __name__ == "__main__":
    unittest.main()

