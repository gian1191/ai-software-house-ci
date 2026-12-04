"""
Test per la funzione analizza_app con file nativi (non cartelle, non .asar).
Verifica che venga usato il comando corretto con Ghidra.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from tools.rea_tool import analizza_app


class TestAnalizzaAppNativo(unittest.TestCase):
    """Test per analizza_app con file nativi vs cartelle."""

    def test_file_nativo_genera_comando_analyze_ghidra(self):
        """File nativo temporaneo produce comando con 'analyze', '--provider', 'ghidra'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crea un file nativo (non directory, non .asar)
            nativo_path = Path(tmpdir) / "eseguibile_nativo"
            nativo_path.write_bytes(b"fake binary content")
            uscita_path = Path(tmpdir) / "uscita"

            captured_first_args = {}

            def fake_runner(args, kwargs):
                # Cattura solo la prima chiamata (comando analyze)
                if not captured_first_args:
                    captured_first_args['args'] = args
                    captured_first_args['kwargs'] = kwargs
                # Scrive evidence.json come richiesto
                evidence_file = Path(kwargs['cwd']) / 'evidence.json'
                evidence_file.write_text(json.dumps({"fake": "evidence"}))
                mock_result = MagicMock()
                mock_result.returncode = 0
                mock_result.stderr = ''
                mock_result.stdout = 'ok'
                return mock_result

            result = analizza_app(str(nativo_path), str(uscita_path), runner=fake_runner)

            self.assertTrue(result['ok'])
            # Verifica che il comando contenga 'analyze', '--provider', 'ghidra'
            args = captured_first_args['args']
            self.assertIn('analyze', args)
            self.assertIn('--provider', args)
            self.assertIn('ghidra', args)
            # Non deve contenere 'analyze-javascript-application'
            self.assertNotIn('analyze-javascript-application', args)

    def test_cartella_genera_comando_analyze_javascript_application(self):
        """Cartella temporanea produce comando con 'analyze-javascript-application'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crea una cartella (app JavaScript)
            cartella_path = Path(tmpdir) / "mia_app_js"
            cartella_path.mkdir()
            # Aggiungi un file package.json per simulare app JS
            (cartella_path / "package.json").write_text('{"name": "test"}')
            uscita_path = Path(tmpdir) / "uscita"

            captured_first_args = {}

            def fake_runner(args, kwargs):
                # Cattura solo la prima chiamata (comando analyze)
                if not captured_first_args:
                    captured_first_args['args'] = args
                    captured_first_args['kwargs'] = kwargs
                evidence_file = Path(kwargs['cwd']) / 'evidence.json'
                evidence_file.write_text(json.dumps({"fake": "evidence"}))
                mock_result = MagicMock()
                mock_result.returncode = 0
                mock_result.stderr = ''
                mock_result.stdout = 'ok'
                return mock_result

            result = analizza_app(str(cartella_path), str(uscita_path), runner=fake_runner)

            self.assertTrue(result['ok'])
            args = captured_first_args['args']
            self.assertIn('analyze-javascript-application', args)
            # Il quarto elemento (index 3) deve essere esattamente 'analyze-javascript-application'
            self.assertEqual(args[3], 'analyze-javascript-application')

    def test_file_asar_genera_comando_analyze_javascript_application(self):
        """File .asar produce comando con 'analyze-javascript-application' (trattato come app JS)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crea un file .asar
            asar_path = Path(tmpdir) / "app.asar"
            asar_path.write_bytes(b"fake asar content")
            uscita_path = Path(tmpdir) / "uscita"

            captured_first_args = {}

            def fake_runner(args, kwargs):
                # Cattura solo la prima chiamata (comando analyze)
                if not captured_first_args:
                    captured_first_args['args'] = args
                    captured_first_args['kwargs'] = kwargs
                evidence_file = Path(kwargs['cwd']) / 'evidence.json'
                evidence_file.write_text(json.dumps({"fake": "evidence"}))
                mock_result = MagicMock()
                mock_result.returncode = 0
                mock_result.stderr = ''
                mock_result.stdout = 'ok'
                return mock_result

            result = analizza_app(str(asar_path), str(uscita_path), runner=fake_runner)

            self.assertTrue(result['ok'])
            args = captured_first_args['args']
            self.assertIn('analyze-javascript-application', args)
            # Il quarto elemento (index 3) deve essere esattamente 'analyze-javascript-application'
            self.assertEqual(args[3], 'analyze-javascript-application')


if __name__ == '__main__':
    unittest.main()
