import json
import re
import tempfile
import unittest
from pathlib import Path

from tools.i18n import add_multilingua

PAGE = """<!doctype html><html lang="it"><head><title>Forno</title><style>h1{color:red}</style></head>
<body><header><nav><a href="#a">Prodotti</a></nav></header>
<section><h1>Il pane <em>vero</em></h1><p>Farina locale e lievito madre.</p>
<ul><li>Pane</li><li>Focaccia</li></ul><img src="a.jpg" alt="Pane appena sfornato">
<button>Ordina ora</button><p>12:00</p></section>
<footer><small>© 2026 Forno</small></footer><script>var x = 'testo in script';</script></body></html>"""


def fake_translate(payload: str) -> str:
    data = json.loads(payload)
    return json.dumps({k: "EN: " + v for k, v in data.items()})


class I18nTest(unittest.TestCase):
    def run_on(self, html=PAGE, translate=fake_translate):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            n = add_multilingua(tmp, translate)
            return n, Path(tmp, "index.html").read_text()

    def test_aggiunge_chiavi_dizionario_e_selettore(self):
        n, out = self.run_on()
        self.assertGreaterEqual(n, 7)
        self.assertEqual(len(re.findall(r"data-i18n=", out)), len(re.findall(r'"t\d+":', out)) // 2)
        self.assertIn("const I18N", out)
        self.assertIn('data-lang="en"', out)
        self.assertIn("data-i18n-alt", out)
        self.assertIn("function setLang", out)

    def test_dizionario_contiene_italiano_e_inglese(self):
        _, out = self.run_on()
        data = json.loads(re.search(r"const I18N = (\{.*?\});\nfunction", out, re.S).group(1))
        self.assertEqual(set(data), {"it", "en"})
        self.assertIn("Il pane <em>vero</em>", data["it"].values())
        self.assertTrue(all(v.startswith("EN: ") for v in data["en"].values()))

    def test_senza_traduttore_l_inglese_ripete_l_italiano(self):
        _, out = self.run_on(translate=None)
        data = json.loads(re.search(r"const I18N = (\{.*?\});\nfunction", out, re.S).group(1))
        self.assertEqual(data["it"], data["en"])

    def test_non_tocca_script_stile_orari_e_numeri(self):
        _, out = self.run_on()
        self.assertNotIn('>testo in script', out.split("const I18N")[0].split("<script>")[-1].replace("var x", ""))
        self.assertNotRegex(out, r'<p[^>]*data-i18n[^>]*>12:00</p>')

    def test_applicato_due_volte_resta_una_sola_versione(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(PAGE)
            first = add_multilingua(tmp, fake_translate)
            self.assertGreater(first, 0)
            self.assertEqual(add_multilingua(tmp, fake_translate), first)
            out = Path(tmp, "index.html").read_text()
        self.assertEqual(out.count("const I18N"), 1)
        self.assertEqual(out.count('class="lang-switch"'), 1)
        self.assertEqual(len(re.findall(r"data-i18n=", out)), first - 1)  # una chiave è l'alt dell'immagine

    def test_dopo_una_modifica_del_developer_si_rifa_senza_duplicati(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(PAGE)
            add_multilingua(tmp, fake_translate)
            html = Path(tmp, "index.html").read_text()
            html = re.sub(r'<div class="lang-switch".*?</div>', "", html, flags=re.S)  # il Developer toglie il selettore
            html = html.replace("<footer>", "<footer><p>Nuova frase del Developer</p>")
            Path(tmp, "index.html").write_text(html)
            self.assertGreater(add_multilingua(tmp, fake_translate), 0)
            out = Path(tmp, "index.html").read_text()
        self.assertEqual(out.count("const I18N"), 1)
        self.assertEqual(out.count('class="lang-switch"'), 1)
        self.assertIn("Nuova frase del Developer", out)
        self.assertRegex(out, r'data-i18n="t\d+">Nuova frase del Developer')

    def test_un_dizionario_scritto_a_mano_non_si_tocca(self):
        html = PAGE.replace("</body>", "<script>const I18N = {it:{a:1},en:{a:2}};</script></body>")
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            self.assertEqual(add_multilingua(tmp, fake_translate), 0)
            self.assertEqual(Path(tmp, "index.html").read_text(), html)

    def test_traduzione_rotta_non_ferma_la_pagina(self):
        def broken(_):
            raise RuntimeError("giù")
        n, out = self.run_on(translate=broken)
        self.assertGreater(n, 0)
        self.assertIn("const I18N", out)


if __name__ == "__main__":
    unittest.main()
