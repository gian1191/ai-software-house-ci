"""Lo spezzatore accetta i nomi con il trattino basso."""
import unittest

from tools import spezzatore_scrivi as scrivi


class NomiTest(unittest.TestCase):
    def test_trattino_basso(self):
        self.assertTrue(scrivi.NOME_VALIDO.fullmatch("ombra-1_calcolo"))

    def test_resto_vietato(self):
        for nome in ("_a", "A", "a/b", "a.b", ""):
            self.assertIsNone(scrivi.NOME_VALIDO.fullmatch(nome))


if __name__ == "__main__":
    unittest.main()
