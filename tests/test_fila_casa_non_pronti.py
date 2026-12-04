import tempfile
import unittest
from pathlib import Path

from tools.fila_casa import metti_in_testa, situazione

NON_PRONTI = "finito 2026-11-23 21:52:25 ❌ Servizi non pronti: sistemali e rilancia."


class TestFilaCasaNonPronti(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.runs = Path(cartella.name)
        self.ordini = self.runs / "cotti-ordini"
        self.ordini.mkdir()

    def scrivi(self, fila, stato):
        (self.ordini / "fila.txt").write_text("\n".join(fila) + "\n", encoding="utf-8")
        (self.ordini / "fila-stato.txt").write_text("\n".join(stato) + "\n", encoding="utf-8")

    def test_mai_provato_resta_in_coda_e_si_puo_far_passare(self):
        self.scrivi(["b.txt", "a.txt"], [f"a: {NON_PRONTI}"])
        voci = situazione(self.runs, viva=False)
        self.assertEqual([(v["nome"], v["stato"], v["dettaglio"]) for v in voci],
                         [("b", "in coda", ""), ("a", "in coda", "")])
        self.assertTrue(metti_in_testa(self.runs, "a.txt"))

    def test_finiti_dal_piu_vecchio_al_piu_recente(self):
        self.scrivi(["nuovo.txt", "coda.txt", "vecchio.txt"],
                    ["vecchio: finito 2026-11-23 10:00:00 ✅ approvato",
                     "nuovo: finito 2026-12-03 15:00:00 ✅ approvato"])
        self.assertEqual([v["nome"] for v in situazione(self.runs, viva=False)], ["vecchio", "coda", "nuovo"])
        self.assertFalse(metti_in_testa(self.runs, "nuovo.txt"))


if __name__ == "__main__":
    unittest.main()
