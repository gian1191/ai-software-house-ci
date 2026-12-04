"""Test per la regex IMAGE_USED_RE - verifica match corretti e performance anti-backtracking."""
import re
import time
import unittest
from orchestrator import IMAGE_USED_RE


class TestImageUsedRegex(unittest.TestCase):
    """Test per la regex IMAGE_USED_RE."""

    def test_src_jpg_matches(self):
        """'src=\"foto.jpg\"' deve fare match."""
        self.assertIsNotNone(IMAGE_USED_RE.search('src="foto.jpg"'))

    def test_url_hero_png_matches(self):
        """\"url('hero.png')\" deve fare match."""
        self.assertIsNotNone(IMAGE_USED_RE.search("url('hero.png')"))

    def test_src_html_no_match(self):
        """'src=\"pagina.html\"' NON deve fare match (estensione non immagine)."""
        self.assertIsNone(IMAGE_USED_RE.search('src="pagina.html"'))

    def test_long_string_performance(self):
        """Testo di 5000 caratteri 'a' dopo 'src=\"' deve terminare in < 1 secondo."""
        # Crea una stringa che triggererebbe backtracking super-lineare con quantificatori illimitati
        long_input = 'src="' + "a" * 5000
        start = time.perf_counter()
        result = IMAGE_USED_RE.search(long_input)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 1.0, f"Regex ha impiegato {elapsed:.3f}s, deve essere < 1s")
        # Non deve matchare perché non c'estensione immagine valida
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
