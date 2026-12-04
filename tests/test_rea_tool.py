"""
Test per tools/rea_tool.py
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from tools.rea_tool import percorso_da_analizzare, analizza_app, PAROLE_COPIA


class TestPercorsoDaAnalizzare(unittest.TestCase):
    """Test per la funzione percorso_da_analizzare."""

    def test_senza_parola_copia_restituisce_none(self):
        """Task senza parola di copia deve restituire None."""
        task = "Analizza il progetto in /home/user/progetto"
        self.assertIsNone(percorso_da_analizzare(task))

    def test_con_parola_copia_ma_senza_percorso_restituisce_none(self):
        """Task con parola di copia ma senza percorso valido restituisce None."""
        task = "copia questo progetto"
        self.assertIsNone(percorso_da_analizzare(task))

    def test_con_parola_copia_e_percorso_esistente_restituisce_percorso(self):
        """Task con 'copia' e percorso esistente (tempfile) restituisce il percorso."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crea un file/directory fittizio nel tempdir
            test_path = Path(tmpdir) / "progetto_test"
            test_path.mkdir()
            task = f"copia il progetto in {test_path}"
            result = percorso_da_analizzare(task)
            self.assertEqual(result, str(test_path))

    def test_parole_copia_case_insensitive(self):
        """Le parole di copia vengono rilevate case-insensitive."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_path = Path(tmpdir) / "progetto"
            test_path.mkdir()
            for parola in PAROLE_COPIA:
                with self.subTest(parola=parola):
                    task = f"{parola.upper()} il progetto in {test_path}"
                    result = percorso_da_analizzare(task)
                    self.assertEqual(result, str(test_path), f"Fallito per parola: {parola}")

    def test_percorso_con_punteggiatura_finale_viene_pulito(self):
        """Percorsi con punteggiatura finale vengono puliti correttamente."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_path = Path(tmpdir) / "progetto"
            test_path.mkdir()
            # Test con vari caratteri di punteggiatura finale
            for punteggiatura in ['.', ',', ';', ':', ')']:
                with self.subTest(punteggiatura=punteggiatura):
                    task = f"copia il progetto in {test_path}{punteggiatura}"
                    result = percorso_da_analizzare(task)
                    self.assertEqual(result, str(test_path))

    def test_percorso_non_esistente_restituisce_none(self):
        """Percorso non esistente viene ignorato (restituisce None)."""
        task = "copia il progetto in /percorso/inesistente/mai/esistito"
        self.assertIsNone(percorso_da_analizzare(task))

    def test_percorso_relativo_non_viene_considerato(self):
        """Percorsi relativi non vengono considerati (regex richiede / all'inizio)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_path = Path(tmpdir) / "progetto"
            test_path.mkdir()
            # Percorso relativo
            task = f"copia il progetto in ./progetto"
            self.assertIsNone(percorso_da_analizzare(task))


class TestAnalizzaApp(unittest.TestCase):
    """Test per la funzione analizza_app."""

    def test_percorso_non_assoluto_rifiutato(self):
        """Percorso non assoluto viene rifiutato."""
        result = analizza_app("percorso/relativo", "/tmp/uscita")
        self.assertFalse(result['ok'])
        self.assertEqual(result['errore'], 'percorso non valido')

    def test_percorso_non_esistente_rifiutato(self):
        """Percorso inesistente viene rifiutato."""
        result = analizza_app("/percorso/inesistente", "/tmp/uscita")
        self.assertFalse(result['ok'])
        self.assertEqual(result['errore'], 'percorso non valido')

    def test_runner_finto_exit_0_restituisce_ok_true_con_riassunto(self):
        """Con runner finto che scrive evidence.json e risponde exit 0, ok=True con riassunto."""
        with tempfile.TemporaryDirectory() as tmpdir:
            progetto_path = Path(tmpdir) / "progetto"
            progetto_path.mkdir()
            uscita_path = Path(tmpdir) / "uscita"

            # Runner finto che simula successo
            def fake_runner_success(args, kwargs):
                # Scrive evidence.json fittizio
                evidence_file = Path(kwargs['cwd']) / 'evidence.json'
                evidence_file.write_text(json.dumps({"fake": "evidence"}))
                # Restituisce CompletedProcess con returncode=0
                mock_result = MagicMock()
                mock_result.returncode = 0
                mock_result.stderr = ''
                mock_result.stdout = 'Riassunto dell\'analisi ' + 'x' * 100
                return mock_result

            result = analizza_app(str(progetto_path), str(uscita_path), runner=fake_runner_success)

            self.assertTrue(result['ok'])
            self.assertIn('evidence', result)
            self.assertTrue(result['evidence'].endswith('evidence.json'))
            self.assertIn('riassunto', result)
            self.assertTrue(len(result['riassunto']) <= 6000)
            # Verifica che view.json sia stato creato
            view_file = uscita_path / 'view.json'
            self.assertTrue(view_file.exists())
            with open(view_file) as f:
                view_data = json.load(f)
            self.assertEqual(view_data['source']['kind'], 'evidence-file')
            self.assertEqual(view_data['view']['kind'], 'summary')

    def test_runner_finto_exit_1_restituisce_ok_false(self):
        """Con runner finto che risponde exit 1, ok=False."""
        with tempfile.TemporaryDirectory() as tmpdir:
            progetto_path = Path(tmpdir) / "progetto"
            progetto_path.mkdir()
            uscita_path = Path(tmpdir) / "uscita"

            def fake_runner_fail(args, kwargs):
                mock_result = MagicMock()
                mock_result.returncode = 1
                mock_result.stderr = 'Errore simulato dal runner finto'
                mock_result.stdout = ''
                return mock_result

            result = analizza_app(str(progetto_path), str(uscita_path), runner=fake_runner_fail)

            self.assertFalse(result['ok'])
            self.assertIn('errore', result)
            self.assertIn('exit 1', result['errore'])

    def test_runner_finto_timeout_restituisce_ok_false(self):
        """Con runner finto che solleva TimeoutExpired, ok=False."""
        with tempfile.TemporaryDirectory() as tmpdir:
            progetto_path = Path(tmpdir) / "progetto"
            progetto_path.mkdir()
            uscita_path = Path(tmpdir) / "uscita"

            def fake_runner_timeout(args, kwargs):
                raise subprocess.TimeoutExpired(cmd=args, timeout=900, stderr=b'stderr da timeout')

            result = analizza_app(str(progetto_path), str(uscita_path), runner=fake_runner_timeout)

            self.assertFalse(result['ok'])
            self.assertIn('errore', result)
            self.assertIn('Timeout', result['errore'])

    def test_riassunto_tronca_a_6000_caratteri(self):
        """Il riassunto viene troncato ai primi 6000 caratteri."""
        with tempfile.TemporaryDirectory() as tmpdir:
            progetto_path = Path(tmpdir) / "progetto"
            progetto_path.mkdir()
            uscita_path = Path(tmpdir) / "uscita"

            long_output = 'A' * 10000

            def fake_runner_long(args, kwargs):
                evidence_file = Path(kwargs['cwd']) / 'evidence.json'
                evidence_file.write_text(json.dumps({"fake": "evidence"}))
                mock_result = MagicMock()
                mock_result.returncode = 0
                mock_result.stderr = ''
                mock_result.stdout = long_output
                return mock_result

            result = analizza_app(str(progetto_path), str(uscita_path), runner=fake_runner_long)

            self.assertTrue(result['ok'])
            self.assertEqual(len(result['riassunto']), 6000)
            self.assertEqual(result['riassunto'], 'A' * 6000)


if __name__ == '__main__':
    unittest.main()
