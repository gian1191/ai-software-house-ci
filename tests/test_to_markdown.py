"""Test per tools.to_markdown.pdf_to_markdown."""

import sys
import unittest
from unittest import mock


class ToMarkdownTest(unittest.TestCase):
    """Test della funzione pdf_to_markdown con vari fallback."""

    def test_senza_librerie_restituisce_none(self):
        """Senza docling né pypdf, la funzione restituisce None."""
        with mock.patch.dict(sys.modules, {"docling": None, "pypdf": None}):
            from tools.to_markdown import pdf_to_markdown
            result = pdf_to_markdown("dummy.pdf")
            self.assertIsNone(result)

    def test_con_pypdf_restituisce_testo_unito(self):
        """Con pypdf disponibile, restituisce il testo delle pagine unito da righe vuote."""
        # Crea un modulo pypdf finto
        fake_pypdf = mock.MagicMock()
        
        # Configura PdfReader con pagine che hanno extract_text
        fake_page1 = mock.MagicMock()
        fake_page1.extract_text.return_value = "Pagina 1: Ciao mondo"
        
        fake_page2 = mock.MagicMock()
        fake_page2.extract_text.return_value = "Pagina 2: Secondo testo"
        
        fake_reader = mock.MagicMock()
        fake_reader.pages = [fake_page1, fake_page2]
        
        fake_pypdf.PdfReader.return_value = fake_reader
        
        with mock.patch.dict(sys.modules, {"docling": None, "pypdf": fake_pypdf}):
            from tools.to_markdown import pdf_to_markdown
            result = pdf_to_markdown("dummy.pdf")
            
            self.assertEqual(result, "Pagina 1: Ciao mondo\n\nPagina 2: Secondo testo")
            fake_pypdf.PdfReader.assert_called_once_with("dummy.pdf")

    def test_pypdf_con_pagine_vuote(self):
        """Con pypdf e pagine che restituiscono None/empty, gestisce correttamente."""
        fake_pypdf = mock.MagicMock()
        
        fake_page1 = mock.MagicMock()
        fake_page1.extract_text.return_value = None
        
        fake_page2 = mock.MagicMock()
        fake_page2.extract_text.return_value = ""
        
        fake_page3 = mock.MagicMock()
        fake_page3.extract_text.return_value = "Solo terza pagina"
        
        fake_reader = mock.MagicMock()
        fake_reader.pages = [fake_page1, fake_page2, fake_page3]
        
        fake_pypdf.PdfReader.return_value = fake_reader
        
        with mock.patch.dict(sys.modules, {"docling": None, "pypdf": fake_pypdf}):
            from tools.to_markdown import pdf_to_markdown
            result = pdf_to_markdown("dummy.pdf")
            
            # None e "" diventano "", poi uniti da \n\n
            self.assertEqual(result, "\n\n\n\nSolo terza pagina")


if __name__ == "__main__":
    unittest.main()
