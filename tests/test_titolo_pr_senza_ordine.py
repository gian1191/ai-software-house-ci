"""Senza HOUSE_ORDINE il titolo della PR resta entro 70 caratteri (prima usciva a 89 e la PR era rifiutata)."""
import unittest

from tools import testo_pr

TESTO = "SPIEGAZIONE SEMPLICE: sul telefono i menu, i campi e i pulsanti dei filtri della sala sono piccoli e difficili da toccare con il dito"
RAMO = "ai-house/Ai-Software-House-20261130-191609"


class TitoloSenzaOrdine(unittest.TestCase):
    def test_senza_ordine_massimo_70(self):
        titolo = testo_pr.titolo_con_ordine(None, TESTO, RAMO, massimo=testo_pr.TITOLO_MAX)
        self.assertLessEqual(len(titolo), testo_pr.TITOLO_MAX)

    def test_con_ordine_resta_sotto_120(self):
        titolo = testo_pr.titolo_con_ordine("telefono-2-tocco", TESTO, RAMO)
        self.assertLessEqual(len(titolo), 120)


if __name__ == "__main__":
    unittest.main()
