import tempfile
import unittest
from pathlib import Path

from tools.fila_lettura_ordini import leggi_fila_ordini, leggi_stato_ordini


class TestFilaLetturaOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.runs = Path(temporanea.name)

    def _scrivi(self, cartella, nome, testo):
        (self.runs / cartella).mkdir(exist_ok=True)
        (self.runs / cartella / nome).write_text(testo, encoding='utf-8')

    def test_senza_file(self):
        self.assertEqual(leggi_fila_ordini(self.runs), [])
        self.assertEqual(leggi_stato_ordini(self.runs), {})

    def test_solo_cartella_vecchia(self):
        self._scrivi('cotti-ordini', 'fila.txt', '# commento\n\n a.txt \nb.txt\n')
        self.assertEqual(leggi_fila_ordini(self.runs), ['a.txt', 'b.txt'])

    def test_vince_la_cartella_nuova(self):
        self._scrivi('cotti-ordini', 'fila.txt', 'vecchio.txt\n')
        self._scrivi('ordini-casa', 'fila.txt', 'nuovo.txt\n')
        self.assertEqual(leggi_fila_ordini(self.runs), ['nuovo.txt'])

    def test_stato_tiene_ultima_riga(self):
        self._scrivi('ordini-casa', 'fila-stato.txt', 'a: avviato ieri\nriga strana\na: finito oggi\n')
        self.assertEqual(leggi_stato_ordini(self.runs), {'a': 'finito oggi'})


if __name__ == '__main__':
    unittest.main()
