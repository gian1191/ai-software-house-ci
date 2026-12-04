"""Ritaglio della fascia con il marchio del servizio gratuito."""
import io
import unittest

from tools.imagegen import _watermark_strip, _without_watermark


class TestWatermarkCrop(unittest.TestCase):
    def jpeg(self, width, height):
        from PIL import Image
        out = io.BytesIO()
        Image.new("RGB", (width, height), (10, 120, 200)).save(out, format="JPEG")
        return out.getvalue()

    def test_taglia_in_proporzione_anche_se_la_risoluzione_cambia(self):
        from PIL import Image
        strip = _watermark_strip(720)
        data = self.jpeg(985, round(985 * (720 + strip) / 1280))
        cropped = Image.open(io.BytesIO(_without_watermark(data, 1280, 720)))
        self.assertAlmostEqual(cropped.width / cropped.height, 1280 / 720, delta=0.02)

    def test_dati_non_immagine_restano_invariati(self):
        self.assertEqual(_without_watermark(b"not an image", 1280, 720), b"not an image")


if __name__ == "__main__":
    unittest.main()
