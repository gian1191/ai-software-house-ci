import tempfile
import unittest
from pathlib import Path

from tools import sblocca_attese

LOG = "Unione PR 9 (ai-house/S1)\n"


def _prepara_e_sblocca(riga_seconda: str) -> list[str]:
    """Crea la struttura temporanea, scrive i file e chiama sblocca."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = Path(tmp)
        cartella = runs / "cotti-ordini"
        cartella.mkdir()

        fila_txt = f"a.txt\n# b.txt (IN ATTESA: dopo a in main; {riga_seconda})\n"
        stato_txt = "a: finito 2026-11-12 10:00:00 ✅ approvato dopo 1 cicli (sessione 'S1')\n"

        (cartella / "fila.txt").write_text(fila_txt, encoding="utf-8")
        (cartella / "fila-stato.txt").write_text(stato_txt, encoding="utf-8")

        return sblocca_attese.sblocca(runs, LOG)


class TestSbloccaAtteseBloccato(unittest.TestCase):
    def test_bloccato_fino_ok_titolare(self):
        with self.subTest("con_marcatura_BLOCCATO_FINO_OK_TITOLARE"):
            risultato = _prepara_e_sblocca("BLOCCATO-FINO-OK-TITOLARE")
            self.assertEqual(risultato, [])

        with self.subTest("senza_marcatura"):
            risultato = _prepara_e_sblocca("qualcos'altro")
            self.assertEqual(risultato, ["b.txt"])


if __name__ == "__main__":
    unittest.main()
