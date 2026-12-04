"""Regole del destino del lavoro archiviato."""
import unittest

from tools import archivio_destino_regole as regole


def caso(**extra):
    base = {"fatto": "", "in_fila": False, "testo": "lavoro", "ordine": "ordine-a", "patch": "diff --git a b\n+x\n",
            "righe_stato": [], "gia_rifatto": False, "tentativi": 0}
    return {**base, **extra}


class RegoleTest(unittest.TestCase):
    def destino(self, **extra):
        return regole.decidi(caso(**extra))[0]

    def test_misura(self):
        self.assertEqual(regole.misura("diff --git a b\n+++ b\n+uno\n+due\n-tre\n"), (1, 2))

    def test_fatto_e_in_fila(self):
        self.assertEqual(self.destino(fatto="c'è già"), regole.FATTO)
        self.assertEqual(self.destino(in_fila=True), regole.ATTESA)

    def test_scartati(self):
        self.assertEqual(self.destino(testo=""), regole.SCARTA)
        self.assertEqual(self.destino(ordine="x-spezzato-1-y"), regole.SCARTA)
        self.assertEqual(self.destino(tentativi=2), regole.SCARTA)

    def test_piccolo_mai_rifatto(self):
        self.assertEqual(self.destino(), regole.RILAVORA)

    def test_grande(self):
        self.assertEqual(self.destino(patch="diff --git a b\n" * 6), regole.SPEZZA)
        self.assertEqual(self.destino(patch="+x\n" * 301), regole.SPEZZA)

    def test_gia_fallito(self):
        self.assertEqual(self.destino(gia_rifatto=True), regole.SPEZZA)
        self.assertEqual(self.destino(ordine="rilavora-pr-9"), regole.SPEZZA)
        stato = ["ordine-a: finito ieri non approvato"] * 2
        self.assertEqual(self.destino(righe_stato=stato), regole.SPEZZA)


if __name__ == "__main__":
    unittest.main()
