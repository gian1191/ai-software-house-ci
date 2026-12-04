import tempfile
import unittest
from pathlib import Path

from tools import doc_costanti

TAB = (("tools/m.py", "SOGLIA", "docs/architettura/x.md"),)


class SenzaDocumenti(unittest.TestCase):
    def _repo(self, con_cartella: bool) -> Path:
        d = Path(tempfile.mkdtemp())
        (d / "tools").mkdir()
        (d / "tools" / "m.py").write_text("SOGLIA = 14\n", encoding="utf-8")
        if con_cartella:
            (d / "docs" / "architettura").mkdir(parents=True)
        return d

    def test_senza_cartella_architettura_si_salta(self):
        self.assertEqual(doc_costanti.disallineati(self._repo(False), TAB), [])

    def test_con_cartella_ma_documento_mancante_resta_errore(self):
        with self.assertRaises(FileNotFoundError):
            doc_costanti.disallineati(self._repo(True), TAB)


if __name__ == "__main__":
    unittest.main()
