import tempfile
import unittest
from pathlib import Path

from tools.fila_testa_ordini import metti_in_testa_ordini


class TestFilaTestaOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.runs = Path(temporanea.name)

    def _fila(self, cartella):
        (self.runs / cartella).mkdir(exist_ok=True)
        percorso = self.runs / cartella / 'fila.txt'
        percorso.write_text('# testa\na.txt\nb.txt\n', encoding='utf-8')
        return percorso

    def test_senza_fila(self):
        self.assertFalse(metti_in_testa_ordini(self.runs, 'a.txt'))

    def test_scrive_nella_cartella_vecchia(self):
        fila = self._fila('cotti-ordini')
        self.assertTrue(metti_in_testa_ordini(self.runs, 'b.txt'))
        self.assertEqual(fila.read_text(encoding='utf-8'), '# testa\nb.txt\na.txt\n')

    def test_scrive_nella_cartella_nuova(self):
        vecchia = self._fila('cotti-ordini')
        nuova = self._fila('ordini-casa')
        self.assertTrue(metti_in_testa_ordini(self.runs, 'b.txt'))
        self.assertEqual(nuova.read_text(encoding='utf-8'), '# testa\nb.txt\na.txt\n')
        self.assertEqual(vecchia.read_text(encoding='utf-8'), '# testa\na.txt\nb.txt\n')

    def test_ordine_gia_partito_o_assente(self):
        self._fila('ordini-casa')
        (self.runs / 'ordini-casa' / 'fila-stato.txt').write_text('b: avviato oggi\n', encoding='utf-8')
        self.assertFalse(metti_in_testa_ordini(self.runs, 'b.txt'))
        self.assertFalse(metti_in_testa_ordini(self.runs, 'manca.txt'))


if __name__ == '__main__':
    unittest.main()
