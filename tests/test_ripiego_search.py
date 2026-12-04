import tempfile
import unittest
from pathlib import Path

from tools import ripiego_search as r


class TestRipiegoSearch(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "piccolo.py").write_text("a = 1\n" * 10)
        (self.d / "grande.py").write_text("a = 1\n" * 400)

    def test_dividi_per_dimensione(self):
        self.assertEqual(r.dividi(self.d, ["piccolo.py", "grande.py"]), (["piccolo.py"], ["grande.py"]))

    def test_file_piccolo_si_riscrive_intero(self):
        t = r.richiesta(self.d, ["piccolo.py"])
        self.assertIn("PER INTERO", t)
        self.assertNotIn("FUNZIONE:", t)

    def test_file_grande_si_ritocca(self):
        t = r.richiesta(self.d, ["grande.py"])
        self.assertIn("Non riscrivere il file intero", t)
        self.assertIn("ANCORA:", t)
        self.assertNotIn("PER INTERO", t)

    def test_file_mancante_conta_come_piccolo(self):
        self.assertEqual(r.dividi(self.d, ["non_c_e.py"]), (["non_c_e.py"], []))


if __name__ == "__main__":
    unittest.main()
