import unittest
import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools.imagegen import generate, parse_image_requests


class TestImageGen(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        # Byte JPEG finti (SOI marker + dati minimi)
        self.fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        # Byte PNG finti
        self.fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        # Byte WEBP finti
        self.fake_webp = b"RIFF\x00\x00\x00\x00WEBP"
        # Byte non immagine
        self.fake_text = b"not an image"
        # Byte JPEG grandi (>3MB)
        self.large_jpeg = b"\xff\xd8" + b"x" * (4 * 1024 * 1024)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_fetch(self, content):
        """Crea una funzione fetch che restituisce content."""
        def fetch(url, timeout=90):
            class Resp:
                def __init__(self, data):
                    self.data = data
                def read(self):
                    return self.data
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    pass
            return Resp(content)
        return fetch

    def _make_fetch_error(self, exc=Exception("network error")):
        def fetch(url, timeout=90):
            raise exc
        return fetch

    def test_generate_creates_file_with_fake_jpeg_bytes(self):
        """File creato con byte JPEG finti."""
        fetch = self._make_fetch(self.fake_jpeg)
        dest = os.path.join(self.tmpdir, "assets", "hero.jpg")
        result = generate("a beautiful landscape", dest, fetch=fetch)
        self.assertEqual(result, dest)
        self.assertTrue(os.path.exists(dest))
        with open(dest, "rb") as f:
            self.assertEqual(f.read(), self.fake_jpeg)

    def test_generate_rejects_non_image_bytes(self):
        """Byte non immagine rifiutati (ValueError)."""
        fetch = self._make_fetch(self.fake_text)
        dest = os.path.join(self.tmpdir, "assets", "hero.jpg")
        with self.assertRaises(ValueError):
            generate("a beautiful landscape", dest, fetch=fetch)

    def test_generate_rejects_empty_response(self):
        """Risposta vuota rifiutata."""
        fetch = self._make_fetch(b"")
        dest = os.path.join(self.tmpdir, "assets", "hero.jpg")
        with self.assertRaises(ValueError):
            generate("a beautiful landscape", dest, fetch=fetch)

    def test_generate_rejects_oversized_image(self):
        """Immagine > 3 MB rifiutata."""
        fetch = self._make_fetch(self.large_jpeg)
        dest = os.path.join(self.tmpdir, "assets", "hero.jpg")
        with self.assertRaises(ValueError):
            generate("a beautiful landscape", dest, fetch=fetch)

    def test_generate_accepts_png_and_webp(self):
        """Accetta anche PNG e WEBP validi."""
        for content, ext in [(self.fake_png, ".png"), (self.fake_webp, ".webp")]:
            with self.subTest(ext=ext):
                fetch = self._make_fetch(content)
                dest = os.path.join(self.tmpdir, "assets", f"hero{ext}")
                result = generate("test", dest, fetch=fetch)
                self.assertTrue(os.path.exists(result))





    def test_parse_image_requests_finds_two_lines(self):
        """parse_image_requests trova due righe in una risposta."""
        reply = """
Some text before
IMMAGINE: assets/hero.jpg | A beautiful sunset over mountains
More text
IMMAGINE: images/logo.png | Company logo with blue colors
Text after
"""
        results = parse_image_requests(reply)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0], ("assets/hero.jpg", "A beautiful sunset over mountains"))
        self.assertEqual(results[1], ("images/logo.png", "Company logo with blue colors"))

    def test_parse_image_requests_case_insensitive(self):
        """parse_image_requests è case-insensitive."""
        reply = "immagine: assets/test.jpg | a test image"
        results = parse_image_requests(reply)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0], "assets/test.jpg")

    def test_parse_image_requests_validates_description_length(self):
        """parse_image_requests valida lunghezza descrizione (5-400)."""
        # Troppo corta
        reply_short = "IMMAGINE: assets/test.jpg | hi"
        self.assertEqual(parse_image_requests(reply_short), [])

        # Giusta
        reply_ok = "IMMAGINE: assets/test.jpg | a valid description"
        self.assertEqual(len(parse_image_requests(reply_ok)), 1)

        # Troppo lunga
        reply_long = "IMMAGINE: assets/test.jpg | " + "x" * 500
        self.assertEqual(parse_image_requests(reply_long), [])




if __name__ == "__main__":
    unittest.main()
