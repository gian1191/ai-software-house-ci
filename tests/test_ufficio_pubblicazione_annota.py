import tempfile
import unittest
from pathlib import Path

from tools import ufficio_pubblicazione as pubblicazione


class TestAnnotaSenzaRegistro(unittest.TestCase):
    def test_restituisce_le_stesse_schede_senza_aggiunte(self):
        schede = [{"status": "approvata", "pr_url": "https://github.com/a/b/pull/7"}]
        with tempfile.TemporaryDirectory() as cartella:
            esito = pubblicazione.annota(schede, Path(cartella))
        self.assertIs(esito, schede)
        self.assertNotIn("pubblicazione", esito[0])


if __name__ == "__main__":
    unittest.main()
