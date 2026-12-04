import unittest

from tools import doppioni_python as d

DOPPIO = "import x\n\n\ndef test_a():\n    return 1\n\n\ndef test_b():\n    return 2\n\n\ndef test_a():\n    return 3\n"


class DoppioniTest(unittest.TestCase):
    def test_tiene_l_ultima(self):
        nuovo, nomi = d.togli_doppioni(DOPPIO)
        self.assertEqual(nomi, ["test_a"])
        self.assertEqual(nuovo.count("def test_a"), 1)
        self.assertIn("return 3", nuovo)
        self.assertNotIn("return 1", nuovo)
        compile(nuovo, "x", "exec")

    def test_nessun_doppione_identico(self):
        t = "def a():\n    pass\n"
        self.assertEqual(d.togli_doppioni(t), (t, []))

    def test_sintassi_rotta_identica(self):
        self.assertEqual(d.togli_doppioni("def (:"), ("def (:", []))


if __name__ == "__main__":
    unittest.main()
