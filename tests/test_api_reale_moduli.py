"""Test per tools/api_reale_moduli.py"""
import tempfile
import unittest
from pathlib import Path

from tools.api_reale_moduli import (
    nomi_pubblici,
    moduli_citati,
    nomi_non_definiti,
    istruzione,
)


class TestNomiPubblici(unittest.TestCase):
    def test_nomi_pubblici_estrazione_base(self):
        """Funzioni, classi e assegnazioni semplici pubbliche in ordine."""
        sorgente = "def a(): pass\n_b = 1\nclass C: pass\nX = 2\n"
        self.assertEqual(nomi_pubblici(sorgente), ["a", "C", "X"])

    def test_nomi_pubblici_sintassi_errata(self):
        """Codice con errore di sintassi restituisce lista vuota."""
        sorgente = "def a(:\n    pass\n"  # parentesi non chiusa
        self.assertEqual(nomi_pubblici(sorgente), [])


class TestModuliCitati(unittest.TestCase):
    def test_moduli_citati_da_errore_mypy(self):
        """Estrae il nome del modulo dall'errore mypy attr-defined."""
        feedback = (
            'tools/x.py:9: error: Module "tools.cartella_ordini" '
            'has no attribute "cartella_ordini"  [attr-defined]'
        )
        self.assertEqual(moduli_citati(feedback), ["tools.cartella_ordini"])

    def test_moduli_citati_massimo_tre(self):
        """Al massimo 3 moduli unici."""
        feedback = "\n".join([
            f'tools/x.py: error: Module "mod{i}" has no attribute "x"'
            for i in range(5)
        ])
        self.assertEqual(len(moduli_citati(feedback)), 3)

    def test_moduli_citati_nessun_errore(self):
        """Feedback senza errori mypy restituisce lista vuota."""
        self.assertEqual(moduli_citati("tutto ok"), [])


class TestNomiNonDefiniti(unittest.TestCase):
    def test_nomi_non_definiti_da_errore_ruff(self):
        """Estrae (nome, file) dall'errore ruff F821."""
        feedback = "F821 Undefined name `res`\n   --> tools/workspace.py:77:12"
        self.assertEqual(nomi_non_definiti(feedback), [("res", "tools/workspace.py")])

    def test_nomi_non_definiti_massimo_tre(self):
        """Al massimo 3 coppie uniche."""
        feedback = "\n".join([
            f"F821 Undefined name `var{i}`\n   --> file{i}.py:1:1"
            for i in range(5)
        ])
        self.assertEqual(len(nomi_non_definiti(feedback)), 3)

    def test_nomi_non_definiti_nessun_errore(self):
        """Feedback senza errori F821 restituisce lista vuota."""
        self.assertEqual(nomi_non_definiti("tutto ok"), [])


class TestIstruzione(unittest.TestCase):
    def test_istruzione_modulo_esistente(self):
        """Modulo esistente: elenca i nomi pubblici."""
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            modulo_path = radice / "tools" / "m.py"
            modulo_path.parent.mkdir(parents=True)
            modulo_path.write_text("def f(): pass\n", encoding="utf-8")
            feedback = 'Module "tools.m" has no attribute "inesistente"'
            risultato = istruzione(feedback, radice)
            self.assertIn("tools.m", risultato)
            self.assertIn("f", risultato)
            self.assertIn("SOLO questi nomi", risultato)

    def test_istruzione_modulo_inesistente(self):
        """Modulo inesistente: chiede di scriverlo per intero."""
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            feedback = 'Module "tools.inesistente" has no attribute "x"'
            risultato = istruzione(feedback, radice)
            self.assertIn("non esiste", risultato)
            self.assertIn("scrivilo PER INTERO", risultato)

    def test_istruzione_nome_non_definito(self):
        """Nome non definito: indica di aggiungere import o definizione."""
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            feedback = "F821 Undefined name `res`\n   --> tools/workspace.py:77:12"
            risultato = istruzione(feedback, radice)
            self.assertIn("res", risultato)
            self.assertIn("tools/workspace.py", risultato)
            self.assertIn("non è né importato né definito", risultato)

    def test_istruzione_senza_errori(self):
        """Feedback senza errori restituisce stringa vuota."""
        self.assertEqual(istruzione("tutto ok", Path(".")), "")


if __name__ == "__main__":
    unittest.main()
