"""Test per tools/lavoro_nascosto.py."""
import unittest

from tools.lavoro_nascosto import segna_nascoste


def sessione(**valori):
    return {"stato": "ferma", "aperta": False, "secondi": 4000, **valori}


class TestLavoroNascosto(unittest.TestCase):
    def test_ferma_da_oltre_un_ora(self):
        self.assertTrue(segna_nascoste([sessione()])[0]["nascosta"])

    def test_casi_da_mostrare(self):
        casi = (sessione(secondi=100), sessione(secondi=3600), sessione(aperta=True),
                sessione(stato="lavora"), sessione(secondi=None))
        for caso in casi:
            with self.subTest(caso=caso):
                self.assertNotIn("nascosta", segna_nascoste([caso])[0])

    def test_originale_non_modificata(self):
        originale = sessione()
        segna_nascoste([originale])
        self.assertNotIn("nascosta", originale)


if __name__ == "__main__":
    unittest.main()
