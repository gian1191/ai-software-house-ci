import unittest
from tools.research import _senza_titolo

class TestSenzaTitolo(unittest.TestCase):
    def test_titolo_markdown_con_testo(self):
        """Test che Rimuove solo la prima riga se inizia con #"""
        input_text = "# Titolo\nQuesto è il testo."
        expected = "Questo è il testo."
        self.assertEqual(_senza_titolo(input_text), expected)

    def test_solo_testo(self):
        """Test che Non modifica il testo se non inizia con #"""
        input_text = "Solo testo senza titolo."
        expected = "Solo testo senza titolo."
        self.assertEqual(_senza_titolo(input_text), expected)

    def test_solo_titolo_senza_a_capo(self):
        """Test che Restituisce vuoto se c'è solo il titolo"""
        input_text = "# Solo titolo"
        expected = ""
        self.assertEqual(_senza_titolo(input_text), expected)

if __name__ == '__main__':
    unittest.main()
