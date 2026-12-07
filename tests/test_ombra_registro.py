import tempfile
import unittest
from pathlib import Path

from tools import ombra_registro

DATA = r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} '


class TestOmbraRegistro(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.file = Path(self.dir.name) / 'runs' / 'land-ombra.log'

    def tearDown(self):
        self.dir.cleanup()

    def test_riga_mirata(self):
        esito = {'moduli': ['test_a', 'test_b'], 'suite_intera': False, 'motivo': ''}
        riga = ombra_registro.scrivi_riga(esito, self.file)
        self.assertRegex(riga, DATA + r'ombra: mirato 2 moduli \[test_a,test_b\]$')
        self.assertEqual(self.file.read_text(encoding='utf-8').splitlines(), [riga])

    def test_riga_suite_intera(self):
        esito = {'moduli': [], 'suite_intera': True, 'motivo': 'file senza test'}
        riga = ombra_registro.scrivi_riga(esito, self.file)
        self.assertRegex(riga, DATA + r'ombra: suite intera \(file senza test\)$')

    def test_riga_non_calcolabile(self):
        esito = {'moduli': [], 'suite_intera': True, 'motivo': 'non calcolabile'}
        riga = ombra_registro.scrivi_riga(esito, self.file)
        self.assertRegex(riga, DATA + r'ombra: non calcolabile$')

    def test_esito_suite_si_accoda(self):
        verde = ombra_registro.registra_esito_suite(True, 12.4, self.file)
        rosso = ombra_registro.registra_esito_suite(False, 540, self.file)
        self.assertRegex(verde, DATA + r'suite reale: VERDE in 12 s$')
        self.assertRegex(rosso, DATA + r'suite reale: ROSSO in 540 s$')
        self.assertEqual(self.file.read_text(encoding='utf-8').splitlines(), [verde, rosso])


if __name__ == '__main__':
    unittest.main()
