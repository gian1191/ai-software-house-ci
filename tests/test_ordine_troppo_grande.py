"""Test per la regola 'ordine troppo grande'."""

import unittest

from tools.ordine_troppo_grande import troppo_grande, file_citati, MAX_FILE, MAX_CICLI_PRECEDENTI


class TestOrdineTroppoGrande(unittest.TestCase):
    """Suite di test per verificare la logica di troppo_grande."""

    def test_due_file_citati_restituisce_false(self):
        """Due file citati → troppo_grande restituisce False (sotto la soglia)."""
        testo = "FILE: src/a.py\nFILE: src/b.py\nAltro testo"
        self.assertFalse(troppo_grande(testo))

    def test_quattro_file_citati_restituisce_true(self):
        """Quattro file citati → troppo_grande restituisce True (sopra MAX_FILE=3)."""
        testo = "FILE: src/a.py\nFILE: src/b.py\nFILE: src/c.py\nFILE: src/d.py"
        self.assertTrue(troppo_grande(testo))

    def test_un_file_ma_cicli_precedenti_7_restituisce_true(self):
        """Un solo file citato ma cicli_precedenti=7 → True (soglia cicli raggiunta)."""
        testo = "FILE: src/solo.py"
        self.assertTrue(troppo_grande(testo, cicli_precedenti=7))

    def test_testo_senza_righe_file_restituisce_false(self):
        """Testo senza righe FILE: → troppo_grande restituisce False."""
        testo = "Questo è un ordine senza riferimenti a file.\nNessun FILE: qui."
        self.assertFalse(troppo_grande(testo))

    def test_file_citati_estrae_percorsi_corretti(self):
        """file_citati trova i percorsi nelle righe FILE: e ignora il resto."""
        testo = "FILE: path/to/file1.py\nQualcosa\nFILE: path/to/file2.py\nFILE:  \nFILE:path/senza/spazio.py"
        percorsi = file_citati(testo)
        self.assertEqual(percorsi, {"path/to/file1.py", "path/to/file2.py", "path/senza/spazio.py"})

    def test_soglia_esatta_max_file_non_e_troppo_grande(self):
        """Esattamente MAX_FILE file → non è troppo grande (deve essere > MAX_FILE)."""
        testo = "\n".join(f"FILE: f{i}.py" for i in range(MAX_FILE))
        self.assertFalse(troppo_grande(testo))

    def test_soglia_esatta_max_cicli_e_troppo_grande(self):
        """cicli_precedenti == MAX_CICLI_PRECEDENTI → è troppo grande (>=)."""
        testo = "FILE: uno.py"
        self.assertTrue(troppo_grande(testo, cicli_precedenti=MAX_CICLI_PRECEDENTI))


if __name__ == "__main__":
    unittest.main()
