import tempfile
import unittest
from pathlib import Path

from orchestrator import false_css_claims


class FalseCssClaimsTest(unittest.TestCase):
    def test_scarta_accuse_su_variabili_definite(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(":root{--space-md:1rem}.a{padding:var(--space-md)}")
            vere = {"gravita": "ALTO", "problema": "--space-xl non è definita in :root"}
            false = {"gravita": "ALTO", "problema": "--space-md non è definita in :root"}
            self.assertEqual(false_css_claims([vere, false], Path(tmp)), [false])


if __name__ == "__main__":
    unittest.main()
