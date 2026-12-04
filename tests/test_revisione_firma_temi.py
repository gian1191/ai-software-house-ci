import unittest
import tempfile
from pathlib import Path

from tools.revisione_firma import scrivi, impronta, temi_validi


class TestRevisioneFirmaTemi(unittest.TestCase):
    """Test per la funzione temi_validi."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.radice = self.temp_dir.name
        self.chiave = b"chiave-di-prova"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_cartella_assente_ritorna_set_vuoto(self):
        """Cartella assente -> set()."""
        risultato = temi_validi(self.radice, lambda t: ("commit", "impronta"), self.chiave)
        self.assertEqual(risultato, set())

    def test_due_revisioni_solo_impronta_giusta_valida(self):
        """Due revisioni, una con impronta corretta e una vecchia -> solo la giusta."""
        tema_ok = "tema-ok"
        tema_old = "tema-old"
        commit = "abc123"
        imp = impronta("diff")
        scrivi(self.radice, tema_ok, commit, imp, {"approvato": True}, self.chiave)
        scrivi(self.radice, tema_old, commit, "impronta-vecchia", {"approvato": True}, self.chiave)

        def calcola(tema):
            return commit, imp

        risultato = temi_validi(self.radice, calcola, self.chiave)
        self.assertIn(tema_ok, risultato)
        self.assertNotIn(tema_old, risultato)

    def test_calcola_impronta_valueerror_salta_tema(self):
        """calcola_impronta che solleva ValueError per un tema -> quel tema non compare."""
        tema = "tema-err"
        commit = "abc123"
        imp = impronta("diff")
        scrivi(self.radice, tema, commit, imp, {"approvato": True}, self.chiave)

        def calcola(t):
            if t == tema:
                raise ValueError("boom")
            return commit, imp

        risultato = temi_validi(self.radice, calcola, self.chiave)
        self.assertNotIn(tema, risultato)

    def test_revisione_non_approvata_non_compare(self):
        """Revisione con esito non approvato -> non compare."""
        tema = "tema-bocciato"
        commit = "abc123"
        imp = impronta("diff")
        scrivi(self.radice, tema, commit, imp, {"approvato": False}, self.chiave)

        def calcola(t):
            return commit, imp

        risultato = temi_validi(self.radice, calcola, self.chiave)
        self.assertNotIn(tema, risultato)


if __name__ == "__main__":
    unittest.main()
