'''La scheda da riaprire viene dall indirizzo, poi dalla memoria, altrimenti è quella delle attive.'''

import shutil
import subprocess
import unittest

from tools.scheda_ricordata_scelta import SCELTA

NODE = shutil.which('node')


def scegli(indirizzo, memoria):
    script = SCELTA + 'process.stdout.write(scegli(process.argv[1], process.argv[2]));'
    esito = subprocess.run([NODE, '-e', script, indirizzo, memoria], capture_output=True, text=True, check=True)
    return esito.stdout


@unittest.skipUnless(NODE, 'serve node')
class TestSchedaRicordataScelta(unittest.TestCase):
    def test_senza_nulla_si_apre_attive(self):
        self.assertEqual(scegli('', ''), 'active')

    def test_vince_l_indirizzo(self):
        self.assertEqual(scegli('#scheda=fila', 'claude'), 'fila')

    def test_senza_indirizzo_vale_la_memoria(self):
        self.assertEqual(scegli('', 'revisore'), 'revisore')

    def test_valori_strani_si_ignorano(self):
        self.assertEqual(scegli('#scheda=boh', 'x'), 'active')
        self.assertEqual(scegli('#scheda=boh', 'all'), 'all')


if __name__ == '__main__':
    unittest.main()
