import tempfile
import unittest
from pathlib import Path

from tools import ordine_import_mancanti as m

ORDINE = """FILE: tools/a.py
<<<<<<< SEARCH
from pathlib import Path
=======
from pathlib import Path

from tools import land_messaggi
>>>>>>> REPLACE
"""


class TestImportMancanti(unittest.TestCase):
    def test_trova_i_moduli_importati(self):
        self.assertEqual(m.moduli_importati("from tools import a, b as c\nfrom tools.d import x"), ["a", "b", "d"])

    def test_modulo_mancante(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tools").mkdir()
            self.assertEqual(m.moduli_mancanti(ORDINE, Path(tmp)), ["tools/land_messaggi.py"])

    def test_modulo_presente(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tools").mkdir()
            (Path(tmp) / "tools" / "land_messaggi.py").write_text("x = 1\n")
            self.assertEqual(m.moduli_mancanti(ORDINE, Path(tmp)), [])

    def test_modulo_creato_dallo_stesso_ordine(self):
        testo = ORDINE + "\nFILE NUOVO: tools/land_messaggi.py\n<<<FILE\nx = 1\nFILE>>>\n"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(m.moduli_mancanti(testo, Path(tmp)), [])


class AggancioOrchestrator(unittest.TestCase):
    def test_ordine_non_parte(self):
        src = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")
        self.assertIn("ordine_import_mancanti.moduli_mancanti(task,", src)


    def test_regex_senza_backtracking_su_righe_lunghe(self):
        import time
        riga = "from tools import" + " " * 50000 + "!"
        inizio = time.monotonic()
        self.assertEqual(m.moduli_importati(riga), [])
        self.assertLess(time.monotonic() - inizio, 1.0)

    def test_import_con_spazi_e_virgole(self):
        self.assertEqual(m.moduli_importati("from tools import   a ,b"), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
