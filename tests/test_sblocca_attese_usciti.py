"""Sblocco quando l'ordine da cui si dipende è già uscito dalla fila o è stato ripreso fuori dalla fila."""
import tempfile
import unittest
from pathlib import Path

from tools import sblocca_attese

LOG = "Promozione da sviluppo abc: Unione PR 717 (ai-house/S1)\n"
ATTESA = "# c/2.txt (IN ATTESA: dopo c/1-regole in main; poi togliere il #)\n"


def _sblocca(esito: str, log: str = LOG) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp)
        cartella = runs / "cotti-ordini"
        cartella.mkdir()
        (cartella / "fila.txt").write_text(ATTESA, encoding="utf-8")
        (cartella / "fila-stato.txt").write_text(f"c-1-regole: finito 2026-12-04 {esito}\n", encoding="utf-8")
        return sblocca_attese.sblocca(runs, log)


class UscitiDallaFilaTest(unittest.TestCase):
    def test_ordine_tolto_dalla_fila(self):
        self.assertEqual(_sblocca("✅ approvato dopo 1 cicli (sessione 'S1')"), ["c/2.txt"])

    def test_ripreso_fuori_dalla_fila(self):
        self.assertEqual(_sblocca("✅ approvato (ripreso fuori dalla fila, sessione 'S1')"), ["c/2.txt"])

    def test_non_in_main_resta_in_attesa(self):
        self.assertEqual(_sblocca("✅ approvato dopo 1 cicli (sessione 'S1')", "Unione PR 1 (ai-house/ALTRA)\n"), [])

    def test_non_approvato_resta_in_attesa(self):
        self.assertEqual(_sblocca("⛔ interrotta: la sessione 'S1' non è finita"), [])


if __name__ == "__main__":
    unittest.main()
