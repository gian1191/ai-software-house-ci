import tempfile
import unittest
from pathlib import Path

from tools import doc_costanti


def repo(valore_codice, testo_doc):
    d = Path(tempfile.mkdtemp())
    (d / "tools").mkdir()
    (d / "docs").mkdir()
    (d / "tools" / "m.py").write_text(f"ALTRO = 1\nSOGLIA = {valore_codice}  # commento\n")
    (d / "docs" / "d.md").write_text(testo_doc)
    return d


TAB = (("tools/m.py", "SOGLIA", "docs/d.md"),)


class DocCostantiTest(unittest.TestCase):
    def test_numero_giusto(self):
        self.assertEqual(doc_costanti.disallineati(repo(14, "Vale `SOGLIA = 14` ora."), TAB), [])

    def test_numero_vecchio(self):
        problemi = doc_costanti.disallineati(repo(14, "Vale `SOGLIA = 15` ora."), TAB)
        self.assertEqual(len(problemi), 1)
        self.assertIn("SOGLIA vale 14", problemi[0])

    def test_numero_con_testo_in_mezzo(self):
        self.assertEqual(doc_costanti.disallineati(repo(90, "`SOGLIA` (90 secondi)"), TAB), [])

    def test_numero_che_contiene_quello_giusto_non_basta(self):
        self.assertEqual(len(doc_costanti.disallineati(repo(14, "`SOGLIA = 140`"), TAB)), 1)

    def test_costante_assente_nel_codice(self):
        d = repo(14, "SOGLIA = 14")
        problemi = doc_costanti.disallineati(d, (("tools/m.py", "NON_C_E", "docs/d.md"),))
        self.assertIn("non trovo", problemi[0])

    def test_i_documenti_veri_sono_giusti(self):
        radice = Path(__file__).resolve().parents[1]
        self.assertEqual(doc_costanti.disallineati(radice), [])


if __name__ == "__main__":
    unittest.main()
