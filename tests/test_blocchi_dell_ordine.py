import tempfile
import unittest
from pathlib import Path

from tools import blocchi_dell_ordine as b

ORDINE = """Spiegazione.
FILE: tools/a.py
<<<<<<< SEARCH
    x = 1
=======
    x = 1
    y = 2
>>>>>>> REPLACE

FILE NUOVO: tests/test_a.py
<<<FILE
import unittest
FILE>>>
"""


class TestBlocchiDellOrdine(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "tools").mkdir()
        (self.d / "tests").mkdir()
        (self.d / "tools/a.py").write_text("def f():\n    x = 1\n")

    def test_blocchi_che_si_applicano_diventano_la_risposta(self):
        r = b.risposta_dall_ordine(ORDINE, self.d)
        self.assertIsNotNone(r)
        self.assertIn("tools/a.py", r)
        self.assertIn("tests/test_a.py", r)

    def test_search_che_non_corrisponde_torna_al_modello(self):
        (self.d / "tools/a.py").write_text("def f():\n    z = 9\n")
        self.assertIsNone(b.risposta_dall_ordine(ORDINE, self.d))

    def test_file_citato_senza_blocco_torna_al_modello(self):
        self.assertIsNone(b.risposta_dall_ordine(ORDINE + "\nFILE NUOVO: tools/b.py\n", self.d))

    def test_ordine_senza_blocchi(self):
        self.assertIsNone(b.risposta_dall_ordine("crea una funzione", self.d))


if __name__ == "__main__":
    unittest.main()
