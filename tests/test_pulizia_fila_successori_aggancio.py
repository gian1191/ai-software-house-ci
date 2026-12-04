import tempfile
import unittest
from pathlib import Path

from tools import pulizia_fila
from tools.percorsi_ordini import cartella_ordini

OK = "finito 2026-11-11 19:05:39 ✅ approvato dopo 1 cicli (sessione 'x')"


class TestAgganciaSuccessori(unittest.TestCase):
    def test_passo_propone_l_ordine_sostituito(self):
        with tempfile.TemporaryDirectory() as t:
            cwd = Path(t)
            (cwd / "runs" / "cotti-ordini").mkdir(parents=True)
            cartella = cartella_ordini(cwd / "runs")
            cartella.mkdir(parents=True, exist_ok=True)
            (cartella / "fila.txt").write_text("b-2.txt\nb-2b.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text(f"b-2b: {OK}\n", encoding="utf-8")
            righe = pulizia_fila.passo(cwd, "20261201", leggi=lambda percorso: None, registra=lambda r: None)
            self.assertEqual(len(righe), 1)
            self.assertIn("b-2.txt", righe[0])
            self.assertIn("b-2b", righe[0])


if __name__ == "__main__":
    unittest.main()
