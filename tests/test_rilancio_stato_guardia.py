import tempfile
import unittest
from pathlib import Path

from tools import rilancio_stato, rilancio_stato_guardia, stati_sessione

ORA = '2026-12-05T10:00:00'


class TestRilancioStatoGuardia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cartella = Path(self.tmp.name) / 's1'
        self.cartella.mkdir()

    def registra(self, *stati):
        for stato in stati:
            stati_sessione.registra(self.cartella, stato, 'prova', ORA)

    def test_senza_storia_si_puo(self):
        self.assertIsNone(rilancio_stato_guardia.blocco(self.cartella, 'non approvata'))
        self.assertEqual(list(self.cartella.iterdir()), [])

    def test_dopo_un_rifacimento_si_puo(self):
        self.registra('non approvata', 'da rifare', 'in corso')
        self.assertIsNone(rilancio_stato_guardia.blocco(self.cartella, 'non approvata'))

    def test_dopo_due_rifacimenti_non_approvata_si_blocca(self):
        self.registra('non approvata', 'da rifare', 'in corso', 'non approvata', 'da rifare', 'in corso')
        self.assertEqual(rilancio_stato_guardia.blocco(self.cartella, 'non approvata'),
                         {'ok': False, 'testo': rilancio_stato.TESTO_TROPPI_RIFACIMENTI})
        self.assertIsNone(rilancio_stato_guardia.blocco(self.cartella, 'ferma?'))

    def test_file_gia_non_approvata_al_tetto_si_blocca(self):
        self.registra('non approvata', 'da rifare', 'in corso', 'non approvata', 'da rifare', 'in corso', 'non approvata')
        self.assertFalse(rilancio_stato_guardia.blocco(self.cartella, 'errore')['ok'])


if __name__ == '__main__':
    unittest.main()
