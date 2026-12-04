"""Verifica contrasto WCAG dei colori «scheda» su fondo bianco (#ffffff).

Per ogni ruolo, riserva e neutro calcola il contrasto del colore «scheda»
con la formula WCAG 2 (luminanza relativa con linearizzazione sRGB) e
richiede almeno 3.0. Se un valore è sotto soglia, il relativo colore in
templates/office/app_ruoli.json va scurito mantenendo la tinta.
"""
import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
RUOLI_PATH = REPO_ROOT / "templates" / "office" / "app_ruoli.json"
SFONDO = "#ffffff"
SOGLIA = 3.0


def _canale_lineare(valore):
    """Linearizza un canale sRGB (0-255) secondo WCAG 2."""
    v = valore / 255.0
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def luminanza_relativa(hexcolore):
    """Luminanza relativa WCAG di un colore esadecimale #rrggbb."""
    s = hexcolore.lstrip("#")
    r = int(s[0:2], 16)
    g = int(s[2:4], 16)
    b = int(s[4:6], 16)
    return (
        0.2126 * _canale_lineare(r)
        + 0.7152 * _canale_lineare(g)
        + 0.0722 * _canale_lineare(b)
    )


def contrasto(primo, secondo):
    """Rapporto di contrasto WCAG tra due colori esadecimali."""
    l1 = luminanza_relativa(primo)
    l2 = luminanza_relativa(secondo)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


class TestOfficeUxRuoliContrasto(unittest.TestCase):
    """Contrasto minimo 3.0 dei colori «scheda» su #ffffff."""

    def setUp(self):
        """Carica app_ruoli.json e raccoglie coppie (etichetta, colore scheda)."""
        self.assertTrue(RUOLI_PATH.exists(), f"File non trovato: {RUOLI_PATH}")
        self.data = json.loads(RUOLI_PATH.read_text(encoding="utf-8"))

        self.coppie = []
        for ruolo in self.data["ruoli"]:
            self.coppie.append((f"ruolo:{ruolo['id']}", ruolo["scheda"]))
        for r in self.data["riserva"]:
            self.coppie.append((f"riserva:{r['id']}", r["scheda"]))
        self.coppie.append(("neutro", self.data["neutro"]["scheda"]))

    def test_coppie_trovate(self):
        """Ci devono essere 15 colori «scheda» da controllare."""
        self.assertEqual(len(self.coppie), 15)

    def test_contrasto_scheda_su_bianco(self):
        """Ogni colore «scheda» ha contrasto >= 3.0 su #ffffff."""
        fallimenti = []
        for etichetta, colore in self.coppie:
            valore = contrasto(colore, SFONDO)
            if valore < SOGLIA:
                fallimenti.append(f"{etichetta} ({colore}) - contrasto {valore:.2f}")
        
        if fallimenti:
            self.fail(f"Contrasto insufficiente per i seguenti colori:\n" +
                     "\n".join(fallimenti))




if __name__ == "__main__":
    unittest.main()
