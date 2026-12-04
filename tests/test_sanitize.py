import tempfile
import unittest
from pathlib import Path

from tools.sanitize import sanitize_invented


class SanitizeTest(unittest.TestCase):
    def run_on(self, html, task="landing"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            n = sanitize_invented(tmp, task)
            return n, Path(tmp, "index.html").read_text()

    def test_toglie_la_riga_del_telefono(self):
        n, out = self.run_on('<ul><li>Via Roma 1</li><li><svg></svg> Tel: 0185 770 000</li></ul>')
        self.assertEqual(n, 1)
        self.assertIn("Via Roma 1", out)
        self.assertNotIn("0185", out)
        self.assertNotIn("<svg", out)

    def test_toglie_il_link_tel(self):
        n, out = self.run_on('<p><a href="tel:+390185123456">Chiama</a></p><p>Ciao</p>')
        self.assertEqual(n, 1)
        self.assertNotIn("tel:", out)
        self.assertIn("Ciao", out)

    def test_toglie_solo_la_frase_con_l_anno(self):
        n, out = self.run_on('<p>Pesce fresco ogni mattina. Dal 1968 serviamo il mare sulla tua tavola. Vieni a trovarci.</p>')
        self.assertEqual(n, 1)
        self.assertIn("Pesce fresco ogni mattina", out)
        self.assertIn("Vieni a trovarci", out)
        self.assertNotIn("1968", out)

    def test_toglie_il_fatto_anche_nella_meta_description(self):
        n, out = self.run_on('<meta name="description" content="Ristorante a Camogli dal 1968. Pesce fresco.">')
        self.assertEqual(n, 1)
        self.assertNotIn("1968", out)
        self.assertIn("Pesce fresco", out)

    def test_dati_dati_dal_task_restano(self):
        n, out = self.run_on("<p>Tel 0185 412345, dal 1968</p>", "ristorante dal 1968, telefono 0185 412345")
        self.assertEqual(n, 0)
        self.assertIn("1968", out)

    def test_css_e_copyright_non_si_toccano(self):
        html = "<style>a{margin:0 12 100}</style><footer>© 2026 Porto Lento</footer>"
        n, out = self.run_on(html)
        self.assertEqual((n, out), (0, html))


if __name__ == "__main__":
    unittest.main()


class CardPhotosTest(unittest.TestCase):
    def test_mette_le_foto_nelle_schede_senza(self):
        from tools.sanitize import attach_card_photos
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "assets").mkdir()
            for n in ("hero.jpg", "piatto-1.jpg", "piatto-2.jpg", "piatto-3.jpg"):
                Path(tmp, "assets", n).write_bytes(b"x")
            cards = "".join('<article class="card"><h3>Piatto %d</h3><p>x</p></article>' % i for i in range(1, 4))
            Path(tmp, "index.html").write_text('<img src="assets/hero.jpg"><section>%s</section>' % cards)
            self.assertEqual(attach_card_photos(tmp), 3)
            out = Path(tmp, "index.html").read_text()
            self.assertEqual(out.count("assets/piatto-"), 3)
            self.assertIn('alt="Piatto 1"', out)

    def test_schede_che_hanno_gia_le_foto_non_si_toccano(self):
        from tools.sanitize import attach_card_photos
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "assets").mkdir()
            Path(tmp, "assets", "piatto-9.jpg").write_bytes(b"x")
            cards = "".join('<article class="card"><img src="assets/a%d.jpg"><h3>P%d</h3></article>' % (i, i) for i in range(3))
            html = "<section>%s</section>" % cards
            Path(tmp, "index.html").write_text(html)
            self.assertEqual(attach_card_photos(tmp), 0)
            self.assertEqual(Path(tmp, "index.html").read_text(), html)


class CardPhotoMatchingTest(unittest.TestCase):
    def test_abbina_le_foto_al_nome_del_piatto(self):
        from tools.sanitize import attach_card_photos
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "assets").mkdir()
            for n in ("branzino-al-sale.jpg", "fritto-misto.jpg", "spaghetti-ricci.jpg"):
                Path(tmp, "assets", n).write_bytes(b"x")
            titles = ["Spaghetti ai ricci di mare", "Fritto misto di paranza", "Branzino in crosta di sale"]
            cards = "".join('<article class="card"><h3>%s</h3><p>x €24</p></article>' % t for t in titles)
            Path(tmp, "index.html").write_text("<section>%s</section>" % cards)
            self.assertEqual(attach_card_photos(tmp), 3)
            out = Path(tmp, "index.html").read_text()
            for title, photo in zip(titles, ("spaghetti-ricci", "fritto-misto", "branzino-al-sale")):
                self.assertRegex(out, r'src="assets/%s.jpg" alt="%s"' % (photo, title))


class OrphansTest(unittest.TestCase):
    def run_on(self, html, task="landing"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            n = sanitize_invented(tmp, task)
            return n, Path(tmp, "index.html").read_text()

    def test_toglie_l_etichetta_rimasta_senza_numero(self):
        n, out = self.run_on('<p class="a">Via Roma 1</p><p class="b">Tel. </p><p>Ciao</p>')
        self.assertGreater(n, 0)
        self.assertNotIn("Tel.", out)
        self.assertIn("Via Roma 1", out)

    def test_toglie_la_frase_tagliata_dopo_il_telefono(self):
        n, out = self.run_on('<p>Risponderemo presto. Per urgenze chiama il 0185 770 000.</p>')
        self.assertNotIn("chiama il", out)
        self.assertNotIn("0185", out)
        self.assertIn("Risponderemo presto", out)

    def test_senza_dati_inventati_non_cambia_nulla(self):
        html = "<p>Per informazioni scrivici una email.</p><p>Telefono</p>"
        n, out = self.run_on(html, "landing con un campo telefono")
        self.assertEqual(out.count("Per informazioni"), 1)


class CardPhotosGeneratedTest(unittest.TestCase):
    def test_se_non_ci_sono_foto_da_rimettere_si_creano_dalle_schede(self):
        from tools.sanitize import attach_card_photos
        made = []

        def make(prompt, dest):
            made.append(prompt)
            Path(dest).write_bytes(b"x")

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "assets").mkdir()
            Path(tmp, "assets", "hero.jpg").write_bytes(b"x")
            cards = "".join('<article class="card"><h3>Prodotto %d</h3><p>Descrizione %d lunga abbastanza</p><span>€%d</span></article>' % (i, i, i) for i in range(1, 4))
            Path(tmp, "index.html").write_text("<section>%s</section>" % cards)
            self.assertEqual(attach_card_photos(tmp, make=make), 3)
            out = Path(tmp, "index.html").read_text()
            self.assertEqual(len(made), 3)
            self.assertIn("Prodotto 1", made[0])
            self.assertIn("Descrizione 1", made[0])
            self.assertEqual(out.count("assets/scheda-"), 3)
            self.assertTrue(Path(tmp, "assets", "scheda-1.jpg").exists())

    def test_foto_non_creata_non_ferma_le_altre(self):
        from tools.sanitize import attach_card_photos

        def make(prompt, dest):
            if "Prodotto 2" in prompt:
                raise RuntimeError("limite")
            Path(dest).write_bytes(b"x")

        with tempfile.TemporaryDirectory() as tmp:
            cards = "".join('<article class="card"><h3>Prodotto %d</h3><p>Descrizione %d</p><span>€%d</span></article>' % (i, i, i) for i in range(1, 4))
            Path(tmp, "index.html").write_text("<section>%s</section>" % cards)
            self.assertEqual(attach_card_photos(tmp, make=make), 2)
