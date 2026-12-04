import tempfile
import unittest
from pathlib import Path

from tools import pulizia_tutta


class PuliziaTuttaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.chiamate: list[tuple[str, bool]] = []

    def fase(self, nome, righe=(), errore=None):
        def funzione(cwd, oggi, applica, esegui):
            self.chiamate.append((nome, applica))
            if errore:
                raise errore
            return list(righe)
        return nome, funzione

    def test_senza_esegui_le_fasi_non_agiscono(self):
        fasi = [self.fase("a"), self.fase("b")]
        pulizia_tutta.passo_tutto(self.cwd, "20261121", applica=False, fasi=fasi)
        self.assertTrue(all(applica is False for _, applica in self.chiamate))

    def test_con_esegui_le_fasi_girano_in_ordine(self):
        fasi = [self.fase("uno", ["r1"]), self.fase("due", ["r2"]), self.fase("tre", ["r3"])]
        righe = pulizia_tutta.passo_tutto(self.cwd, "20261121", applica=True, fasi=fasi)
        self.assertEqual([n for n, _ in self.chiamate], ["uno", "due", "tre"])
        self.assertTrue(all(applica for _, applica in self.chiamate))
        self.assertEqual(righe, ["r1", "r2", "r3"])

    def test_fase_che_fallisce_non_ferma_le_altre(self):
        fasi = [self.fase("uno", ["r1"]), self.fase("due", errore=RuntimeError("boom")), self.fase("tre", ["r3"])]
        righe = pulizia_tutta.passo_tutto(self.cwd, "20261121", applica=True, fasi=fasi)
        self.assertEqual(righe, ["r1", "fase due non riuscita: boom", "r3"])

    def test_nessuna_riga(self):
        self.assertEqual(pulizia_tutta.passo_tutto(self.cwd, "20261121", fasi=[self.fase("a")]), [])


if __name__ == "__main__":
    unittest.main()
