"""Test per tools.a - copertura completa delle funzioni."""
import unittest
from tools import a


class TestA(unittest.TestCase):
    def test_f_restituisce_somma(self):
        self.assertEqual(a.f(), 3)

    def test_g_restituisce_due(self):
        self.assertEqual(a.g(), 2)


if __name__ == "__main__":
    unittest.main()
