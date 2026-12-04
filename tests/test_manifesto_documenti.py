import unittest
from pathlib import Path

from tools import promuovi

MANIFESTO = (Path(__file__).resolve().parent.parent / "tools" / "produzione_manifesto.txt").read_text(encoding="utf-8")


class ManifestoDocumentiTest(unittest.TestCase):
    def test_in_main_solo_guida_e_readme(self):
        scelti = promuovi.filtra(
            ["docs/guida/01-cosa-fa.md", "docs/architettura/01-panoramica.md", "docs/NRT.md", "README.md", "tools/a.py"],
            MANIFESTO,
        )
        self.assertEqual(scelti, ["docs/guida/01-cosa-fa.md", "README.md", "tools/a.py"])


if __name__ == "__main__":
    unittest.main()
