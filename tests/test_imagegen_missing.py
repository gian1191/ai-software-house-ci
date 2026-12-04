"""missing_image_requests: immagini citate nel codice ma non ancora create."""
import tempfile
import unittest
from pathlib import Path

from tools.imagegen import missing_image_requests


class TestMissingImageRequests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_usa_l_alt_come_descrizione(self):
        self.write("index.html", '<img src="assets/hero.jpg" alt="Ligurian harbour at dawn">')
        self.assertEqual(missing_image_requests(self.root, ["index.html"]),
                         [("assets/hero.jpg", "Ligurian harbour at dawn")])

    def test_file_gia_presente(self):
        self.write("assets/hero.jpg", "x")
        self.write("index.html", '<img src="assets/hero.jpg" alt="Ligurian harbour at dawn">')
        self.assertEqual(missing_image_requests(self.root, ["index.html"]), [])

    def test_url_remoti_e_cartelle_non_ammesse(self):
        self.write("index.html", '<img src="http://x.it/a.jpg"><img src="src/x.jpg">')
        self.assertEqual(missing_image_requests(self.root, ["index.html"]), [])

    def test_doppioni_e_css(self):
        self.write("index.html", '<img src="assets/a.jpg" alt="x"><img src="./assets/a.jpg" alt="x">')
        self.write("style.css", "body { background: url(images/bg-sea.png) }")
        got = missing_image_requests(self.root, ["index.html", "style.css"])
        self.assertEqual(got, [("assets/a.jpg", "a photo"), ("images/bg-sea.png", "bg sea photo")])


if __name__ == "__main__":
    unittest.main()
