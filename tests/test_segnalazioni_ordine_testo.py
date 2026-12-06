"""Prove del nome e del testo dell'ordine di correzione."""
import unittest

from tools import copertura_pubblico_auto as auto
from tools import segnalazioni_ordine_testo as ot


class NomeTest(unittest.TestCase):
    def test_nome_stabile_e_ben_formato(self):
        nome = ot.nome_ordine("sviluppo", "a")
        self.assertEqual(nome, ot.nome_ordine("sviluppo", "a"))
        self.assertTrue(nome.startswith(ot.PREFISSO))
        self.assertTrue(nome.endswith(".txt"))
        self.assertEqual(len(nome), len(ot.PREFISSO) + 10 + len(".txt"))

    def test_nome_cambia_con_elenco_e_ramo(self):
        base = ot.nome_ordine("sviluppo", "a")
        self.assertNotEqual(base, ot.nome_ordine("sviluppo", "b"))
        self.assertNotEqual(base, ot.nome_ordine("ai-house/x", "a"))


class TestoTest(unittest.TestCase):
    def test_con_originale(self):
        testo = ot.testo_ordine("ai-house/x", "python:S3516 f.py:4", "lavoro di partenza")
        self.assertTrue(testo.startswith("SPIEGAZIONE SEMPLICE:"))
        self.assertIn("PARTE TECNICA:", testo)
        self.assertIn("ai-house/x", testo)
        self.assertIn("python:S3516 f.py:4", testo)
        self.assertIn(auto.ORIGINALE + "lavoro di partenza", testo)

    def test_senza_originale(self):
        testo = ot.testo_ordine("sviluppo", "elenco", "")
        self.assertNotIn(auto.ORIGINALE, testo)
        self.assertTrue(testo.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
