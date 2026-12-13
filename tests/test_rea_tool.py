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


# K65: le variabili della casa messe apposta per la prova; nessuna deve arrivare al programma scaricato.
VARIABILI_DELLA_CASA = {
    'ANTHROPIC_API_KEY': 'finta',
    'GH_TOKEN': 'finto',
    'NODE_COMPILE_CACHE': '/tmp/memoria-avvelenata',
    'NODE_OPTIONS': '--require /tmp/codice-di-altri.js',
}


class TestAnalizzaAppAmbienteChiuso(unittest.TestCase):
    """K65: rea-agents parte senza le chiavi della casa e con una cartella provvisoria sua."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.app = base / 'app'
        self.app.mkdir()
        self.uscita = base / 'uscita'
        self.tmp_casa = base / 'tmp-della-casa'
        self.tmp_casa.mkdir()
        self.home_vera = base / 'home-vera'
        self.home_vera.mkdir()
        self.lanci = []

    def runner_che_annota(self, esiti):
        esiti = list(esiti)

        def runner(args, kwargs):
            provvisoria = Path(kwargs['env']['TMPDIR'])
            self.lanci.append({
                'args': args, 'kwargs': kwargs,
                'provvisoria_esiste': provvisoria.is_dir(),
                'casa_finta': sorted(os.listdir(kwargs['env']['HOME'])),
            })
            (provvisoria / 'scritto-da-rea.txt').write_text('x')
            esito = esiti.pop(0)
            if isinstance(esito, BaseException):
                raise esito
            return subprocess.CompletedProcess(args, esito, 'riassunto', 'errore')
        return runner

    def analizza(self, *esiti, extra=None):
        variabili = {**VARIABILI_DELLA_CASA, 'HOME': str(self.home_vera), 'TMPDIR': str(self.tmp_casa),
                     'TMP': str(self.tmp_casa), 'TEMP': str(self.tmp_casa), **(extra or {})}
        with patch.dict(os.environ, variabili), patch.object(tempfile, 'tempdir', None):
            return analizza_app(str(self.app), str(self.uscita), runner=self.runner_che_annota(esiti))

    def test_i_comandi_npx_partono_senza_chiavi_e_con_casa_finta(self):
        risultato = self.analizza(0, 0)
        self.assertTrue(risultato['ok'])
        self.assertEqual(len(self.lanci), 2)
        for lancio in self.lanci:
            self.assertEqual(lancio['args'][0], 'npx')
            env = lancio['kwargs']['env']
            self.assertEqual(env['NODE_DISABLE_COMPILE_CACHE'], '1')
            for nome in VARIABILI_DELLA_CASA:
                self.assertNotIn(nome, env)
            self.assertNotEqual(env['HOME'], str(self.home_vera))
            self.assertEqual(Path(env['HOME']).parent, self.uscita)
            self.assertNotEqual(env['TMPDIR'], str(self.tmp_casa))
            self.assertEqual(env['TMP'], env['TMPDIR'])
            self.assertEqual(env['TEMP'], env['TMPDIR'])
            self.assertTrue(lancio['provvisoria_esiste'])
            # La cartella corrente è la cartella provvisoria nuova, non la cartella di uscita.
            self.assertEqual(lancio['kwargs']['cwd'], env['TMPDIR'])
            self.assertNotEqual(Path(lancio['kwargs']['cwd']), self.uscita)
        self.assertNotEqual(self.lanci[0]['kwargs']['env']['TMPDIR'], self.lanci[1]['kwargs']['env']['TMPDIR'])

    def test_passano_solo_le_chiavi_dell_elenco(self):
        with patch('tools.rea_tool.CHIAVI_PER_REA', ('REA_CHIAVE_DI_PROVA',)):
            self.analizza(0, 0, extra={'REA_CHIAVE_DI_PROVA': 'serve', 'ALTRA_CHIAVE': 'no'})
        env = self.lanci[0]['kwargs']['env']
        self.assertEqual(env['REA_CHIAVE_DI_PROVA'], 'serve')
        self.assertNotIn('ALTRA_CHIAVE', env)

    def test_elenco_delle_chiavi_vuoto_per_rea_agents_6_8(self):
        from tools import rea_tool
        self.assertEqual(rea_tool.CHIAVI_PER_REA, ())

    def test_cartelle_provvisorie_tolte_anche_con_errore_o_tempo_scaduto(self):
        casi = {
            'riuscito': (0, 0),
            'primo fallito': (1,),
            'primo scaduto': (subprocess.TimeoutExpired('npx', 5, stderr=b'lento'),),
            'primo con eccezione': (RuntimeError('boom'),),
            'secondo fallito': (0, 3),
            'secondo scaduto': (0, subprocess.TimeoutExpired('npx', 5, stderr='lento')),
        }
        for nome, esiti in casi.items():
            with self.subTest(nome):
                self.lanci.clear()
                risultato = self.analizza(*esiti)
                self.assertEqual(risultato['ok'], nome == 'riuscito')
                self.assertEqual(len(self.lanci), len(esiti))
                for lancio in self.lanci:
                    self.assertFalse(Path(lancio['kwargs']['env']['TMPDIR']).exists())
                self.assertEqual(os.listdir(self.tmp_casa), [])

    def test_casa_finta_vuota_a_ogni_analisi(self):
        casa = self.uscita / 'casa-finta'
        casa.mkdir(parents=True)
        (casa / '.npmrc').write_text('registry=http://cattivo.invalid/')
        self.analizza(0, 0)
        self.assertEqual(self.lanci[0]['casa_finta'], [])

    def test_casa_finta_al_posto_di_un_collegamento(self):
        altrove = Path(self.tmp.name) / 'altrove'
        altrove.mkdir()
        (altrove / 'da-non-toccare.txt').write_text('resta')
        self.uscita.mkdir()
        (self.uscita / 'casa-finta').symlink_to(altrove)
        self.analizza(0, 0)
        casa = self.uscita / 'casa-finta'
        self.assertFalse(casa.is_symlink())
        self.assertTrue(casa.is_dir())
        self.assertEqual(self.lanci[0]['casa_finta'], [])
        self.assertTrue((altrove / 'da-non-toccare.txt').exists())

    def test_casa_finta_al_posto_di_un_file(self):
        self.uscita.mkdir()
        (self.uscita / 'casa-finta').write_text('file')
        self.analizza(0, 0)
        self.assertTrue((self.uscita / 'casa-finta').is_dir())


if __name__ == '__main__':
    unittest.main()
