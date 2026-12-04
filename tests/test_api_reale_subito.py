import tempfile
import unittest
from pathlib import Path

from tools import api_reale_moduli

SORGENTE = '''
def passo(cartella, esegui=None) -> bool:
    return True

def _privata():
    pass

class Giro:
    pass
'''


class TestApiSubito(unittest.TestCase):
    def test_firme_pubbliche(self):
        self.assertEqual(api_reale_moduli.firme_pubbliche(SORGENTE),
                         ["passo(cartella, esegui=None) -> bool", "class Giro"])

    def test_sintassi_rotta_non_fa_danni(self):
        self.assertEqual(api_reale_moduli.firme_pubbliche("def ("), [])

    def test_ordine_che_cita_un_modulo_esistente(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "tools").mkdir()
            (Path(cartella) / "tools" / "giro.py").write_text(SORGENTE, encoding="utf-8")
            testo = api_reale_moduli.api_citata("Riusa tools/giro.py e tools/non_esiste.py", Path(cartella))
        self.assertIn("tools/giro.py: passo(cartella, esegui=None) -> bool", testo)
        self.assertNotIn("non_esiste", testo)

    def test_nessun_modulo_citato_vuoto(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(api_reale_moduli.api_citata("Fai una cosa", Path(cartella)), "")


if __name__ == "__main__":
    unittest.main()
