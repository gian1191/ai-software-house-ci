"""Frontend: riconoscimento del task e riassunto del DESIGN.md nei prompt."""
import tempfile
import unittest
from pathlib import Path

import orchestrator


class TestFrontendSkills(unittest.TestCase):
    def test_parole_intere(self):
        self.assertTrue(orchestrator.is_frontend_task("Crea una landing page per un ristorante"))
        self.assertTrue(orchestrator.is_frontend_task("sistema il CSS del sito"))
        self.assertFalse(orchestrator.is_frontend_task("fai il build della guida con il quindi"))

    def test_digest_parte_dai_colori(self):
        work = Path(tempfile.mkdtemp())
        (work / "DESIGN.md").write_text('---\nname: x\n---\n\nintro\n\ncolors:\n  primary: "#533afd"\n  ink: "#0d253d"\n')
        digest = orchestrator.design_digest(work)
        self.assertIn("#533afd", digest)
        self.assertIn("valori esatti", digest)
        self.assertNotIn("intro", digest)

    def test_senza_design_md_nessun_riassunto(self):
        self.assertEqual(orchestrator.design_digest(Path(tempfile.mkdtemp())), "")


if __name__ == "__main__":
    unittest.main()
