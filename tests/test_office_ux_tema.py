"""Test per i file di tema dell'ufficio (app_tema.css, app_tema.js)."""
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
CSS_PATH = REPO_ROOT / "templates" / "office" / "app_tema.css"
JS_PATH = REPO_ROOT / "templates" / "office" / "app_tema.js"


class TestOfficeTema(unittest.TestCase):
    """Verifica che i file di tema contengano i valori richiesti."""

    def test_css_esiste(self):
        self.assertTrue(CSS_PATH.exists(), f"Manca {CSS_PATH}")

    def test_js_esiste(self):
        self.assertTrue(JS_PATH.exists(), f"Manca {JS_PATH}")

    def test_css_contiene_valori_richiesti(self):
        """Il CSS deve contenere i colori chiave e la media query."""
        self.assertTrue(CSS_PATH.exists())
        css = CSS_PATH.read_text(encoding="utf-8")

        # Colori richiesti dal criterio di accettazione
        self.assertIn("#eef1ec", css, "Manca --app-bg chiaro #eef1ec")
        self.assertIn("#111310", css, "Manca --app-testo chiaro / --app-bg scuro #111310")
        self.assertIn("#163300", css, "Manca --app-azione chiaro #163300")
        self.assertIn("#9fe870", css, "Manca --app-azione-viva / --app-azione scuro #9fe870")

        # Selettori per tema scuro
        self.assertIn("prefers-color-scheme", css, "Manca @media (prefers-color-scheme: dark)")
        self.assertIn('[data-tema="scuro"]', css, 'Manca selettore :root[data-tema="scuro"]')
        self.assertIn('[data-tema="chiaro"]', css, 'Manca selettore :root:not([data-tema="chiaro"]) nel media query')

    def test_js_contiene_richiesti(self):
        """Il JS deve contenere localStorage, try/catch e dataset.tema."""
        self.assertTrue(JS_PATH.exists())
        js = JS_PATH.read_text(encoding="utf-8")

        self.assertIn("localStorage", js, "Manca localStorage")
        self.assertIn("try", js, "Manca try/catch")
        self.assertIn("dataset.tema", js, "Manca dataset.tema")
        self.assertIn("AppTema", js, "Manca window.AppTema")
        self.assertIn("leggi", js, "Manca metodo leggi()")
        self.assertIn("imposta", js, "Manca metodo imposta()")
        self.assertIn('"auto"', js, "Manca valore 'auto'")
        self.assertIn('"chiaro"', js, "Manca valore 'chiaro'")
        self.assertIn('"scuro"', js, "Manca valore 'scuro'")
        self.assertIn("app-tema", js, "Manca chiave localStorage 'app-tema'")


if __name__ == "__main__":
    unittest.main()
