import os
import sys
import unittest
from pathlib import Path

from tools import fila_guardie, ordine_semplice

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import nomi_ordine


def _ordine(n: int) -> str:
    return "\n".join(f"FILE: tools/modulo_{i}.py" for i in range(n))


class TestOrdineSemplice(unittest.TestCase):
    def test_fino_al_massimo_va_bene(self):
        self.assertIsNone(ordine_semplice.messaggio(_ordine(5)))

    def test_oltre_il_massimo_si_rifiuta(self):
        self.assertIn("6 file", ordine_semplice.messaggio(_ordine(6)))

    def test_doppioni_contano_una_volta(self):
        self.assertIsNone(ordine_semplice.messaggio(_ordine(2) * 5))

    def test_lunghezza_non_conta(self):
        self.assertIsNone(ordine_semplice.messaggio("parola " * 3000 + _ordine(1)))

    def test_hook_e_fila_rifiutano(self):
        self.assertEqual(nomi_ordine.decidi("ordini/x/o.txt", _ordine(6))[0], "blocca")
        self.assertTrue(fila_guardie.decidi("o", _ordine(6), [], Path.cwd()).startswith("salta:"))
        self.assertEqual(fila_guardie.decidi("o", _ordine(3), [], Path.cwd()), "esegui")


if __name__ == "__main__":
    unittest.main()
