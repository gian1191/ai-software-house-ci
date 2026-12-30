import tempfile
import unittest
from pathlib import Path

from tools import render_check
from tools.render_check import render_problems

C_E_UN_BROWSER = render_check.c_e_un_browser()


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class RenderCheckTest(unittest.TestCase):
    def page(self, html):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        Path(tmp.name, "index.html").write_text(html)
        return tmp.name

    def test_trova_immagine_rotta_e_scorrimento_orizzontale(self):
        found = render_problems(self.page(
            '<body><img src="manca.jpg" width="400" height="300"><div style="width:2000px">x</div></body>'))
        self.assertTrue(any("immagine rotta" in f for f in found))
        self.assertTrue(any("orizzontale" in f for f in found))

    def test_pagina_senza_difetti_non_segnala_nulla(self):
        self.assertEqual(render_problems(self.page("<body><p>Ciao</p></body>")), [
            "[desktop] nella prima schermata non si vede nessuna fotografia",
            "[telefono] nella prima schermata non si vede nessuna fotografia"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class ContrastTest(unittest.TestCase):
    def check(self, html):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return [f for f in render_problems(tmp) if "leggibile" in f]

    def test_testo_chiaro_su_sfondo_chiaro_e_segnalato(self):
        self.assertTrue(self.check('<body style="background:#eee"><h1 style="color:#fafafa">Titolo grande</h1></body>'))

    def test_testo_scuro_su_sfondo_chiaro_va_bene(self):
        self.assertEqual(self.check('<body style="background:#fff"><p style="color:#111">Testo normale qui</p></body>'), [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class VeiledPhotoTest(unittest.TestCase):
    def found(self, html):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return [f for f in render_problems(tmp) if "invisibile" in f]

    def test_velo_opaco_su_una_foto_e_segnalato(self):
        flat = ('<body style="margin:0"><div style="height:400px;background:'
                'linear-gradient(#0d253d,#0d253d),url(data:image/gif;base64,R0lGODlhAQABAAAAACw=)"></div></body>')
        self.assertTrue(self.found(flat))

    def test_foto_con_variazione_va_bene(self):
        varied = ('<body style="margin:0"><div style="height:400px;background:'
                  'linear-gradient(90deg,#102,#fd8),url(data:image/gif;base64,R0lGODlhAQABAAAAACw=)"></div></body>')
        self.assertEqual(self.found(varied), [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class RepairContrastTest(unittest.TestCase):
    def test_ripara_testo_chiaro_su_sfondo_chiaro(self):
        from tools.render_check import repair_contrast
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(
                '<html><head><style>body{background:#eee;margin:0}</style></head>'
                '<body><section><p style="color:#fafafa;font-size:18px">Testo quasi invisibile</p></section></body></html>')
            self.assertEqual(repair_contrast(tmp), 1)
            self.assertIn("Riparazione automatica", Path(tmp, "index.html").read_text())
            self.assertEqual([f for f in render_problems(tmp) if "leggibile" in f], [])

    def test_pagina_a_posto_non_si_tocca(self):
        from tools.render_check import repair_contrast
        with tempfile.TemporaryDirectory() as tmp:
            html = '<html><head><style>body{background:#fff}</style></head><body><p style="color:#111">Ciao</p></body></html>'
            Path(tmp, "index.html").write_text(html)
            self.assertEqual(repair_contrast(tmp), 0)
            self.assertEqual(Path(tmp, "index.html").read_text(), html)


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class DuplicateLabelTest(unittest.TestCase):
    def found(self, html):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return [f for f in render_problems(tmp) if "etichetta" in f]

    def test_etichetta_uguale_al_pulsante_e_segnalata(self):
        self.assertTrue(self.found('<body><section><p>Scopri i piatti</p><h1>Titolo</h1>'
                                   '<a href="#x">Scopri i piatti</a></section></body>'))

    def test_orari_ripetuti_in_tabella_non_sono_un_errore(self):
        self.assertEqual(self.found('<body><section><table><tr><td>Martedì – Domenica</td><td>12:00</td></tr>'
                                    '<tr><td>Martedì – Domenica</td><td>19:00</td></tr></table></section></body>'), [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class CardPhotosTest(unittest.TestCase):
    CARDS = ('<body><section><div>%s</div></section></body>')
    PHOTO = 'url(data:image/gif;base64,R0lGODlhAQABAAAAACw=)'

    def found(self, html, need=True):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return [f for f in render_problems(tmp, cards_need_photos=need) if "schede" in f]

    def test_schede_senza_foto_sono_segnalate(self):
        cards = "".join('<article class="c"><h3>Piatto %d</h3><p>x</p></article>' % i for i in range(3))
        self.assertTrue(self.found(self.CARDS % cards))

    def test_schede_con_foto_vanno_bene(self):
        cards = "".join('<article class="c"><img src="%s" width="50" height="50"><h3>Piatto %d</h3></article>'
                        % ("data:image/gif;base64,R0lGODlhAQABAAAAACw=", i) for i in range(3))
        self.assertEqual(self.found(self.CARDS % cards), [])

    def test_orari_in_tre_riquadri_non_hanno_bisogno_di_foto(self):
        dishes = "".join('<article class="p"><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="50" height="50">'
                         '<h3>Piatto %d</h3><p>€ 2%d,00</p></article>' % (i, i) for i in range(3))
        hours = "".join('<div class="o"><h3>Orario %d</h3><p>12:00</p></div>' % i for i in range(3))
        self.assertEqual(self.found('<body><section>%s</section><section>%s</section></body>' % (dishes, hours)), [])

    def test_senza_richiesta_non_controlla(self):
        cards = "".join('<article class="c"><h3>Piatto %d</h3></article>' % i for i in range(3))
        self.assertEqual(self.found(self.CARDS % cards, need=False), [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class ScrimRepairTest(unittest.TestCase):
    def test_testo_scuro_su_foto_scura_si_ripara_con_un_velo(self):
        from tools.render_check import repair_contrast
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(
                '<html><head><style>body{margin:0}.hero{height:500px;background:#0b1a2c}.hero p{color:#445266;'
                'font-size:20px}</style></head><body><section class="hero"><p>Testo scuro su sfondo scuro</p>'
                '</section></body></html>')
            self.assertGreater(repair_contrast(tmp), 0)
            self.assertEqual([f for f in render_problems(tmp) if "leggibile" in f], [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class BareSectionTest(unittest.TestCase):
    CSS = ("<style>body{margin:0;font-family:sans-serif}.a{padding:96px 0}.c{max-width:1000px;margin:0 auto}"
           ".n{padding:0}</style>")

    def found(self, second_class):
        html = (self.CSS + '<body><section class="a"><div class="c"><h2>Piatti</h2><p>%s</p></div></section>'
                '<section class="%s"><h2>Orari</h2><p>%s</p></section></body>') % ("testo " * 60, second_class, "orario " * 120)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return [f for f in render_problems(tmp) if "impaginazione" in f]

    def test_sezione_nuda_accanto_a_una_impaginata_e_segnalata(self):
        self.assertTrue(self.found("n"))

    def test_sezione_impaginata_come_le_altre_va_bene(self):
        self.assertEqual(self.found("a"), [])


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class ContrastInlineAndButtonsTest(unittest.TestCase):
    def problems(self, html):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            return render_problems(tmp)

    def test_parola_chiara_in_un_titolo_su_sfondo_chiaro_e_segnalata(self):
        found = self.problems('<body style="background:#f4f4f2"><h1 style="font-size:40px">La luce <em style="font-style:normal;'
                              'color:#ffe28a">alla brace</em></h1></body>')
        self.assertTrue(any("leggibile" in f for f in found))

    def test_pulsanti_centrati_sotto_un_titolo_a_sinistra_sono_segnalati(self):
        html = ('<style>body{margin:0}.w{width:1200px;margin:0 auto}.b{display:inline-block;padding:10px 24px;'
                'background:#533afd;color:#fff}</style><body><div class="w"><h1 style="text-align:left">Titolo</h1>'
                '<div style="text-align:center"><a class="b" href="#">Ordina</a><a class="b" href="#">Info</a></div></div></body>')
        self.assertTrue(any("pulsanti" in f for f in self.problems(html)))

    def test_pulsanti_allineati_a_sinistra_vanno_bene(self):
        html = ('<style>body{margin:0}.w{width:1200px;margin:0 auto}.b{display:inline-block;padding:10px 24px;'
                'background:#533afd;color:#fff}</style><body><div class="w"><h1 style="text-align:left">Titolo</h1>'
                '<div><a class="b" href="#">Ordina</a><a class="b" href="#">Info</a></div></div></body>')
        self.assertFalse(any("pulsanti" in f for f in self.problems(html)))


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class RepairOverflowTest(unittest.TestCase):
    def test_ripara_lo_scorrimento_orizzontale_su_telefono(self):
        from tools.render_check import repair_overflow
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(
                '<html><head><style>body{margin:0}nav{display:flex}nav a{white-space:nowrap;padding:0 20px}</style></head>'
                '<body><nav><a href="#">Prodotti artigianali</a><a href="#">Chi siamo davvero</a>'
                '<a href="#">Orari di apertura</a><a href="#">Contatti</a></nav><p>Ciao</p></body></html>')
            before = [f for f in render_problems(tmp) if "orizzontale" in f]
            self.assertTrue(before)
            self.assertGreater(repair_overflow(tmp), 0)
            self.assertEqual([f for f in render_problems(tmp) if "orizzontale" in f], [])

    def test_pagina_senza_scorrimento_non_si_tocca(self):
        from tools.render_check import repair_overflow
        with tempfile.TemporaryDirectory() as tmp:
            html = "<html><body><p>Ciao</p></body></html>"
            Path(tmp, "index.html").write_text(html)
            self.assertEqual(repair_overflow(tmp), 0)
            self.assertEqual(Path(tmp, "index.html").read_text(), html)


@unittest.skipUnless(C_E_UN_BROWSER, render_check.MANCA_BROWSER)
class PseudoElementPhotoTest(unittest.TestCase):
    def test_foto_in_un_pseudo_elemento_conta_come_foto(self):
        html = ('<style>body{margin:0}.hero{position:relative;height:500px;color:#fff;background:#223}'
                '.hero::before{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#102,#fd8),'
                'url(data:image/gif;base64,R0lGODlhAQABAAAAACw=)}.hero h1{position:relative}</style>'
                '<body><header class="hero"><h1>Forno</h1></header></body>')
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            self.assertFalse(any("nessuna fotografia" in f for f in render_problems(tmp)))
