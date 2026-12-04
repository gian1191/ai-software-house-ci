#!/usr/bin/env python3
"""Test per tools/testo_pr.py"""
import unittest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import testo_pr


COSA_OK = "Il controllo delle PR ora blocca quelle senza le sezioni e con il testo troppo corto."


class TestoPrTest(unittest.TestCase):
    """Test per le funzioni di testo_pr.py"""

    def test_titolo_senza_prefisso_e_non_tagliato_a_meta_parola(self):
        t = testo_pr.titolo_pr("SPIEGAZIONE SEMPLICE: il giro delle unioni automatiche (ogni dieci minuti controlla le PR aperte e le unisce).")
        self.assertLessEqual(len(t), testo_pr.TITOLO_MAX)
        self.assertFalse(t.startswith("SPIEGAZIONE"))
        self.assertTrue(t.startswith("il giro delle unioni automatiche"))
        self.assertNotIn("titolo tagliato a metà", testo_pr.controlla_pr(t, "## Cosa cambia\n## Perché\n## Test"))

    def test_titolo_corto_resta_uguale_e_vuoto_ha_valore_di_riserva(self):
        self.assertEqual(testo_pr.titolo_pr("Corregge il blocco delle unioni. Poi altro."), "Corregge il blocco delle unioni")
        self.assertEqual(testo_pr.titolo_pr("  "), "Modifiche della casa")

    def test_log_breve(self):
        log = "\n".join(f"riga {i}" for i in range(100))
        self.assertEqual(len(testo_pr.log_breve(log).splitlines()), testo_pr.LOG_RIGHE)
        self.assertLessEqual(len(testo_pr.log_breve("x" * 5000)), testo_pr.LOG_CARATTERI)

    def test_corpo_ha_le_sezioni_e_passa_il_controllo(self):
        corpo = testo_pr.corpo_pr(COSA_OK, "Perché serve.", "Superati.", "ok\nok")
        self.assertEqual(testo_pr.controlla_pr("Titolo breve", corpo), [])

    def test_controllo_trova_i_difetti(self):
        difetti = testo_pr.controlla_pr("SPIEGAZIONE SEMPLICE: il giro (ogni", "Il\n" * 80)
        self.assertGreaterEqual(len(difetti), 4)

    def test_cosa_cambia_corta_o_non_italiana_e_difetto(self):
        corto = testo_pr.corpo_pr("Cambia A.", "Perché.", "Ok.")
        self.assertIn("«Cosa cambia» più corta di 40 caratteri", testo_pr.controlla_pr("Titolo", corto))
        inglese = testo_pr.corpo_pr("This change makes the checks stricter for every pull request.", "Perché.", "Ok.")
        self.assertIn("«Cosa cambia» non sembra scritta in italiano", testo_pr.controlla_pr("Titolo", inglese))
        self.assertFalse(testo_pr.sembra_italiano("perché"))
        self.assertEqual(testo_pr.testo_sezione("niente", "## Test"), "")

    def test_titolo_corto_con_parentesi_aperta_viene_chiuso(self):
        titolo = testo_pr.titolo_pr("Ai-Software-House: SPIEGAZIONE SEMPLICE: le sessioni messe nel cestino (runs/ce")
        self.assertEqual(titolo, "le sessioni messe nel cestino")
        self.assertNotIn("titolo tagliato a metà", testo_pr.controlla_pr(titolo, "## Cosa cambia\n## Perché\n## Test"))


if __name__ == "__main__":
    unittest.main()
