"""Rete anti-regressione: in main arriva solo la produzione (analisi, report e materiale di lavoro restano fuori)."""
# prova-di-regola
import unittest
from pathlib import Path

from tools import promuovi

RADICE = Path(__file__).resolve().parent.parent
FUORI = ["analisi/piano.md", "skills-sorgenti/x/SKILL.md", "runs/cotti-ordini/fila.txt", "work/tema/a.py",
         "docs/architettura/x.md", "checklist-casa-20261118.md", "ELENCO-sviluppi.md"]
DENTRO = ["tools/promuovi.py", "tests/test_x.py", "skills/a/SKILL.md", "templates/office/index.html",
          "docs/guida/uso.md", "orchestrator.py", ".github/workflows/ci.yml"]


class TestReteManifestoProduzione(unittest.TestCase):
    def setUp(self):
        self.testo = (RADICE / promuovi.MANIFESTO).read_text(encoding="utf-8")

    def test_materiale_di_lavoro_non_va_in_main(self):
        self.assertEqual(promuovi.filtra(FUORI, self.testo), [])

    def test_produzione_va_in_main(self):
        self.assertEqual(promuovi.filtra(DENTRO, self.testo), DENTRO)


if __name__ == "__main__":
    unittest.main()
