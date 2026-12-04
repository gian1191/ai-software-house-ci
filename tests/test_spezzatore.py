import json
import tempfile
import unittest
from pathlib import Path

from tools import spezzatore

ORDINE = lambda n: {"nome": n, "testo": "SPIEGAZIONE SEMPLICE: x\nFILE NUOVO: tools/a.py\nunittest"}
BUONA = json.dumps([ORDINE("a"), ORDINE("b")])


def _cart(d, nomi):
    c = Path(d)
    (c / "fila.txt").write_text("", encoding="utf-8")
    for n in nomi:
        (c / f"{n}.txt").write_text("ordine", encoding="utf-8")
    return c


class SpezzatoreTest(unittest.TestCase):
    def test_senza_modello_non_chiama_niente(self):
        with tempfile.TemporaryDirectory() as d:
            chiamate = []
            r = spezzatore.giro(["x"], _cart(d, ["x"]), lambda n: "m", False, chiama=lambda p: chiamate.append(p) or "")
            self.assertEqual(chiamate, [])
            self.assertIn("nessun modello", r[0][1])

    def test_risposta_valida_scrive_e_accoda(self):
        with tempfile.TemporaryDirectory() as d:
            c = _cart(d, ["x"])
            r = spezzatore.giro(["x"], c, lambda n: "m", True, chiama=lambda p: BUONA)
            self.assertTrue(r[0][1].startswith("spezzato"))
            self.assertEqual(len((c / "fila.txt").read_text().splitlines()), 2)

    def test_risposta_non_valida(self):
        with tempfile.TemporaryDirectory() as d:
            r = spezzatore.giro(["x"], _cart(d, ["x"]), lambda n: "m", True, chiama=lambda p: "boh")
            self.assertTrue(r[0][1].startswith("non spezzato"))

    def test_tetti(self):
        with tempfile.TemporaryDirectory() as d:
            nomi = list("abcde")
            r = spezzatore.giro(nomi, _cart(d, nomi), lambda n: "m", True, chiama=lambda p: "boh")
            self.assertEqual(len(r), 2)
            self.assertEqual(len(spezzatore.giro(nomi, _cart(d, nomi), lambda n: "m", True, chiama=lambda p: "boh", ancora=1)), 1)
            self.assertEqual(spezzatore.giro(nomi, _cart(d, nomi), lambda n: "m", True, ancora=0), [])


if __name__ == "__main__":
    unittest.main()
