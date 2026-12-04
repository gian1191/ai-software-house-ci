"""sanitize: commenti, testo dentro style/script, elementi lunghi, pagina assente e foto delle schede."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sanitize

SCHEDE = "".join(f'<div class="c"><h3>Piatto {n}</h3><p>Buono</p></div>' for n in range(1, 4))


class Piccole(unittest.TestCase):
    def test_i_commenti_non_sono_elementi(self):
        tag = [n["tag"] for n in sanitize._nodes("<!-- x --><p>a</p>")]
        self.assertEqual(tag, ["p"])

    def test_dentro_style_e_script(self):
        html = "<style>a{}</style><p>x</p>"
        self.assertTrue(sanitize._in_skipped(html, 8))
        self.assertFalse(sanitize._in_skipped(html, len(html) - 3))

    def test_senza_elemento_adatto_toglie_solo_il_testo(self):
        self.assertEqual(sanitize._remove_at("ciao 123 mondo", 5, 4, []), "ciao mondo")


class Pagine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_senza_pagina_non_tocca_nulla(self):
        self.assertEqual(sanitize.sanitize_invented(self.root, "task"), 0)
        self.assertEqual(sanitize.attach_card_photos(self.root), 0)
        self.assertEqual(sanitize.attach_card_photos(self.root, page_name="../x"), 0)

    def test_pagina_senza_cartella_assets_e_senza_make(self):
        (self.root / "index.html").write_text(SCHEDE)
        self.assertEqual(sanitize.attach_card_photos(self.root), 0)

    def test_foto_create_dal_titolo_quando_mancano(self):
        (self.root / "index.html").write_text(SCHEDE)
        def crea(prompt, dest):
            Path(dest).write_bytes(b"x")
        self.assertEqual(sanitize.attach_card_photos(self.root, make=crea), 3)
        self.assertEqual((self.root / "index.html").read_text().count("<img"), 3)

    def test_foto_che_non_riesce_a_creare_viene_saltata(self):
        (self.root / "index.html").write_text(SCHEDE)
        self.assertEqual(sanitize.attach_card_photos(self.root, make=mock.Mock(side_effect=OSError)), 0)

    def test_foto_gia_in_assets_abbinate_per_nome_e_per_ordine(self):
        (self.root / "assets").mkdir()
        for nome in ("piatto-1.jpg", "altra.png"):
            (self.root / "assets" / nome).write_bytes(b"x")
        (self.root / "index.html").write_text(SCHEDE)
        self.assertEqual(sanitize.attach_card_photos(self.root), 2)

    def test_senza_foto_da_rimettere(self):
        (self.root / "assets").mkdir()
        (self.root / "index.html").write_text(SCHEDE)
        self.assertEqual(sanitize.attach_card_photos(self.root), 0)


if __name__ == "__main__":
    unittest.main()
