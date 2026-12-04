"""Test per la regex di parsing delle richieste immagini (parse_image_requests)."""

import time
import unittest
from tools.imagegen import parse_image_requests


class TestParseImageRequests(unittest.TestCase):
    """Test per la funzione parse_image_requests."""

    def test_valid_line_returns_path_and_description(self):
        """Riga valida 'IMMAGINE: hero | foto di una pizza' restituisce i due valori."""
        reply = "IMMAGINE: hero | foto di una pizza"
        result = parse_image_requests(reply)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "hero")
        self.assertEqual(result[0][1], "foto di una pizza")

    def test_line_without_pipe_does_not_match(self):
        """Riga senza '|' non produce match."""
        reply = "IMMAGINE: hero senza pipe"
        result = parse_image_requests(reply)
        self.assertEqual(result, [])

    def test_long_input_processed_under_one_second(self):
        """Input di 10k caratteri processato in meno di 1 secondo."""
        # Crea un input lungo con molte righe non valide e una valida alla fine
        long_reply = "\n".join(["IMMAGINE: no pipe qui"] * 500) + "\nIMMAGINE: test | descrizione valida per test performance"
        start = time.perf_counter()
        result = parse_image_requests(long_reply)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 1.0, f"Tempo impiegato: {elapsed:.3f}s, deve essere < 1s")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "test")
        self.assertEqual(result[0][1], "descrizione valida per test performance")

    def test_case_insensitive(self):
        """Il matching è case-insensitive."""
        reply = "immagine: test | descrizione minuscola"
        result = parse_image_requests(reply)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "test")
        self.assertEqual(result[0][1], "descrizione minuscola")

    def test_multiple_valid_lines(self):
        """Più righe valide vengono tutte estratte."""
        reply = "IMMAGINE: path1 | descrizione prima\nIMMAGINE: path2 | descrizione seconda"
        result = parse_image_requests(reply)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], ("path1", "descrizione prima"))
        self.assertEqual(result[1], ("path2", "descrizione seconda"))

    def test_description_too_short_rejected(self):
        """Descrizione troppo corta (< 5 caratteri) viene scartata."""
        reply = "IMMAGINE: test | abc"
        result = parse_image_requests(reply)
        self.assertEqual(result, [])

    def test_description_too_long_rejected(self):
        """Descrizione troppo lunga (> 400 caratteri) viene scartata."""
        long_desc = "a" * 401
        reply = f"IMMAGINE: test | {long_desc}"
        result = parse_image_requests(reply)
        self.assertEqual(result, [])

    def test_whitespace_around_pipe_handled(self):
        """Spazi intorno alla pipe vengono gestiti correttamente."""
        reply = "IMMAGINE:   path   |   descrizione con spazi   "
        result = parse_image_requests(reply)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "path")
        self.assertEqual(result[0][1], "descrizione con spazi")


if __name__ == "__main__":
    unittest.main()
