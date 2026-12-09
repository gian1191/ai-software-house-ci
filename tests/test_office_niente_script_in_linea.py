# prova-di-regola
"""B89: le pagine dell'ufficio non hanno codice scritto dentro l'HTML.

La CSP dell'ufficio dice `script-src 'self'` senza 'unsafe-inline': uno <script> con codice dentro,
o un gestore come onclick="…", nel browser non partirebbe più e la pagina si romperebbe in silenzio.
"""
import re
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
UFFICIO = RADICE / "templates" / "office"

SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
GESTORE = re.compile(r"<[^>]*\son[a-z]+\s*=", re.IGNORECASE)
JAVASCRIPT_URL = re.compile(r"""(?:href|src|action)\s*=\s*["']?\s*javascript:""", re.IGNORECASE)


def problemi(testo: str) -> list[str]:
    """Cosa, in un HTML, avrebbe bisogno di 'unsafe-inline' per funzionare."""
    trovati = []
    for attributi, corpo in SCRIPT.findall(testo):
        if corpo.strip():
            trovati.append("<script> con codice dentro")
        elif "src=" not in attributi.replace(" ", ""):
            trovati.append("<script> senza src")
    if GESTORE.search(testo):
        trovati.append("gestore on…= scritto nell'HTML")
    if JAVASCRIPT_URL.search(testo):
        trovati.append("indirizzo javascript:")
    return trovati


class NienteScriptInLinea(unittest.TestCase):
    def test_il_controllo_riconosce_i_casi_cattivi(self):
        self.assertEqual(problemi('<script src="/static/a.js"></script>'), [])
        self.assertEqual(problemi("<script>alert(1)</script>"), ["<script> con codice dentro"])
        self.assertEqual(problemi("<SCRIPT type=module>\n x()\n</SCRIPT >"), ["<script> con codice dentro"])
        self.assertEqual(problemi("<script></script>"), ["<script> senza src"])
        self.assertEqual(problemi('<button onclick="x()">b</button>'), ["gestore on…= scritto nell'HTML"])
        self.assertEqual(problemi('<a href="javascript:x()">a</a>'), ["indirizzo javascript:"])
        self.assertEqual(problemi('<p class="online">testo onclick= scritto come testo</p>'), [])

    def test_le_pagine_dell_ufficio_non_hanno_codice_dentro(self):
        pagine = sorted(UFFICIO.glob("*.html"))
        self.assertTrue(pagine, "nessuna pagina in templates/office")
        for pagina in pagine:
            with self.subTest(pagina=pagina.name):
                self.assertEqual(problemi(pagina.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
