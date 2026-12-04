"""Test per tools/controllo_sintassi.py"""
import unittest
from tools.controllo_sintassi import sintassi_ok, da_ripristinare


class TestSintassiOk(unittest.TestCase):
    """Test per la funzione sintassi_ok."""

    def test_codice_valido(self):
        """Codice Python corretto → (True, '')."""
        codice = "def ciao():\n    return 42\n\nprint(ciao())"
        ok, msg = sintassi_ok(codice, "test.py")
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_codice_vuoto(self):
        """Stringa vuota → (True, '') perché compila."""
        ok, msg = sintassi_ok("", "vuoto.py")
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_parentesi_non_chiusa(self):
        """Parentesi non chiusa → (False, 'riga N: ...')."""
        codice = "print('ciao'\n"
        ok, msg = sintassi_ok(codice, "test.py")
        self.assertFalse(ok)
        self.assertIn("riga 1", msg)
        self.assertIn("parentesi", msg.lower())

    def test_due_punti_mancanti(self):
        """Due punti mancanti dopo def → (False, 'riga N: ...')."""
        codice = "def ciao()\n    pass"
        ok, msg = sintassi_ok(codice, "test.py")
        self.assertFalse(ok)
        self.assertIn("riga 1", msg)

    def test_indentazione_errata(self):
        """Indentazione errata → (False, 'riga N: ...')."""
        codice = "def ciao():\n  pass\n    pass"
        ok, msg = sintassi_ok(codice, "test.py")
        self.assertFalse(ok)
        self.assertIn("riga", msg)

    def test_nome_file_con_percorso(self):
        """Nome con percorso relativo viene sanificato."""
        codice = "print(1"
        ok, msg = sintassi_ok(codice, "../../evil.py")
        self.assertFalse(ok)
        # Il messaggio non deve contenere il percorso completo
        self.assertNotIn("../", msg)
        self.assertIn("riga 1", msg)

    def test_nome_con_null_byte(self):
        """Null byte nel nome viene rimosso."""
        codice = "print(1"
        ok, msg = sintassi_ok(codice, "file\x00.py")
        self.assertFalse(ok)
        self.assertIn("riga 1", msg)


class TestDaRipristinare(unittest.TestCase):
    """Test per la funzione da_ripristinare."""

    def test_nuovo_rotto_vecchio_ok(self):
        """Vecchio valido, nuovo rotto → True (da ripristinare)."""
        vecchio = "def f():\n    return 1\n"
        nuovo = "def f(:\n    return 1\n"   # parentesi non chiusa: non compila
        self.assertTrue(da_ripristinare(vecchio, nuovo, "test.py"))

    def test_nuovo_valido(self):
        """Nuovo valido → False (non serve ripristinare)."""
        vecchio = "def f():\n    return 1\n"
        nuovo = "def f():\n    return 2\n"
        self.assertFalse(da_ripristinare(vecchio, nuovo, "test.py"))

    def test_entrambi_rotti(self):
        """Entrambi rotti → False (vecchio già rotto)."""
        vecchio = "def f():\n    return 1\n    "
        nuovo = "def f():\n    return 2\n    "
        self.assertFalse(da_ripristinare(vecchio, nuovo, "test.py"))

    def test_vecchio_rotto_nuovo_ok(self):
        """Vecchio rotto, nuovo valido → False (miglioramento)."""
        vecchio = "def f():\n    return 1\n    "
        nuovo = "def f():\n    return 2\n"
        self.assertFalse(da_ripristinare(vecchio, nuovo, "test.py"))

    def test_entrambi_validi(self):
        """Entrambi validi → False."""
        vecchio = "x = 1"
        nuovo = "x = 2"
        self.assertFalse(da_ripristinare(vecchio, nuovo, "test.py"))

    def test_nome_file_con_percorso(self):
        """Percorso nel nome non influisce sul risultato."""
        vecchio = "print(1)"
        nuovo = "print(1"  # parentesi mancante
        self.assertTrue(da_ripristinare(vecchio, nuovo, "subdir/../../file.py"))


if __name__ == "__main__":
    unittest.main()
