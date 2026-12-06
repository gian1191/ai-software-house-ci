"""Il design si sceglie dallo scopo del progetto: nessun marchio nelle skill e nessuna copia di DESIGN.md di brand."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import orchestrator  # noqa: E402
from tools import frontend_controlli  # noqa: E402

MARCHI = re.compile(r"\b(stripe|linear|apple|vercel|notion|airbnb)\b", re.I)


class TestDesignSenzaBrand(unittest.TestCase):
    def test_skill_senza_marchi(self):
        for nome in ("design-md-scopo", "frontend-ordine-di-lavoro"):
            testo = (ROOT / "skills" / f"{nome}.md").read_text(encoding="utf-8")
            self.assertIsNone(MARCHI.search(testo), nome)

    def test_nessuna_copia_automatica_di_brand(self):
        copia = "seed_" + "design_md"
        self.assertFalse(hasattr(frontend_controlli, copia))
        self.assertFalse(hasattr(orchestrator, copia))
        self.assertFalse((ROOT / "skills" / "design-md-brand.md").exists())

    def test_skill_di_scopo_sempre_in_elenco(self):
        self.assertIn("design-md-scopo", orchestrator.FRONTEND_SKILLS)


if __name__ == "__main__":
    unittest.main()
