import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tools.to_markdown
from tools import workspace


class TestPdfContext(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.worktree = Path(self.temp_dir.name)
        # Crea un file PDF minimo (solo header)
        pdf_file = self.worktree / "x.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_pdf_readable(self):
        """Verifica che il Markdown del PDF appaia nel contesto quando pdf_to_markdown restituisce testo."""
        with patch.object(tools.to_markdown, "pdf_to_markdown", return_value="# Titolo\ntesto del pdf"):
            result = workspace.build_code_context(self.worktree, ["x.pdf"], [])
        self.assertIn("testo del pdf", result)

    def test_pdf_unreadable(self):
        """Verifica che compaia la nota 'PDF non leggibile' quando pdf_to_markdown restituisce None."""
        with patch.object(tools.to_markdown, "pdf_to_markdown", return_value=None):
            result = workspace.build_code_context(self.worktree, ["x.pdf"], [])
        self.assertIn("PDF non leggibile", result)


if __name__ == "__main__":
    unittest.main()
