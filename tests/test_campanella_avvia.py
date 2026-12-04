"""Prove automatiche per avvia() della campanella notifiche.

Il progetto non ha un runtime JavaScript: il test legge
templates/office/campanella.js, estrae il corpo di avvia() e verifica
l'ordine delle chiamate (crea con controllo del ritorno, aggiungiStile,
carica, timer), l'indentazione a 2 spazi e la presenza dell'endpoint
/api/notifiche.
"""
import re
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RADICE = Path(__file__).resolve().parent.parent
CAMPANELLA = RADICE / "templates" / "office" / "campanella.js"

PASSI = (
    ("crea", r"if\s*\(\s*!crea\(\)\s*\)\s*return;"),
    ("aggiungiStile", r"aggiungiStile\(\);"),
    ("carica", r"void carica\(\);"),
    ("timer", r"setInterval\("),
)


def leggi_campanella():
    return CAMPANELLA.read_text(encoding="utf-8")


def corpo_avvia(testo):
    inizio = re.search(r"function avvia\(\)\s*\{", testo)
    if not inizio:
        return ""
    indice = inizio.end() - 1
    profondita = 0
    for pos in range(indice, len(testo)):
        if testo[pos] == "{":
            profondita += 1
        elif testo[pos] == "}":
            profondita -= 1
            if profondita == 0:
                return testo[indice + 1:pos]
    return ""


def passi_in_ordine(corpo):
    trovati = []
    for nome, schema in PASSI:
        trovato = re.search(schema, corpo)
        trovati.append((trovato.start() if trovato else -1, nome))
    return [nome for _, nome in sorted(trovati)]


def sequenza_eseguita(corpo, crea_ok=True):
    eseguiti = []
    for nome in passi_in_ordine(corpo):
        eseguiti.append(nome)
        if nome == "crea" and not crea_ok:
            break
    return eseguiti


class TestCampanellaAvvia(unittest.TestCase):
    def setUp(self):
        self.testo = leggi_campanella()
        self.corpo = corpo_avvia(self.testo)

    def test_avvia_trovata(self):
        self.assertTrue(self.corpo.strip(), "funzione avvia() non trovata")

    def test_crea_per_prima_con_controllo(self):
        self.assertRegex(self.corpo, r"if\s*\(\s*!crea\(\)\s*\)\s*return;")
        self.assertEqual(passi_in_ordine(self.corpo)[0], "crea")

    def test_ordine_completo(self):
        self.assertEqual(
            passi_in_ordine(self.corpo),
            ["crea", "aggiungiStile", "carica", "timer"],
        )

    def test_crea_falso_ferma_avvio(self):
        self.assertEqual(sequenza_eseguita(self.corpo, crea_ok=False), ["crea"])

    def test_crea_vero_esegue_tutto(self):
        self.assertEqual(
            sequenza_eseguita(self.corpo),
            ["crea", "aggiungiStile", "carica", "timer"],
        )

    def test_indentazione_2_spazi(self):
        righe = [riga for riga in self.corpo.splitlines() if riga.strip()]
        self.assertTrue(righe)
        for riga in righe:
            self.assertNotIn("\t", riga)
            indent = len(riga) - len(riga.lstrip(" "))
            self.assertGreaterEqual(indent, 2)
            self.assertEqual((indent - 2) % 2, 0, f"indentazione non a 2 spazi: {riga!r}")

    def test_endpoint_notifiche(self):
        self.assertIn("/api/notifiche", self.testo)

    def test_una_istruzione_per_riga(self):
        for riga in self.corpo.splitlines():
            codice = riga.strip()
            if not codice or codice.startswith("//"):
                continue
            self.assertNotRegex(
                codice,
                r";\s*\S",
                f"due istruzioni sulla stessa riga: {riga!r}",
            )

    def test_avvia_invocata(self):
        self.assertRegex(self.testo, r"\n\s*avvia\(\);\s*\n")


if __name__ == "__main__":
    unittest.main()
