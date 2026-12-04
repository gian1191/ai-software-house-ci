import unittest

from tools.fila_ordini_doppioni import doppioni

TESTO = 'SPIEGAZIONE SEMPLICE: aggiunge il pulsante nella pagina.'
APPROVATO = 'finito 2026-12-01 10:00:00 ✅ approvato dopo 1 cicli'


class ProveDoppioni(unittest.TestCase):
    def test_stesso_testo(self):
        trovati = doppioni(['uno-v2.txt'], {'uno': APPROVATO}, {'uno-v2.txt': TESTO}, {'uno': TESTO})
        self.assertEqual(trovati, [('uno-v2.txt', 'doppione di uno, già approvato')])

    def test_testo_diverso(self):
        trovati = doppioni(['due.txt'], {'uno': APPROVATO}, {'due.txt': 'Altro lavoro.'}, {'uno': TESTO})
        self.assertEqual(trovati, [])

    def test_commentato_in_attesa_e_rilavorazione_ignorati(self):
        righe = ['# due.txt', '', 'tre.txt (IN ATTESA)', 'rilavora-pr-1.txt']
        testi = {riga: TESTO for riga in righe}
        self.assertEqual(doppioni(righe, {'uno': APPROVATO}, testi, {'uno': TESTO}), [])

    def test_non_approvato_o_gia_partito(self):
        bocciato = {'uno': 'finito 2026-12-01 10:00:00 ⚠️ non approvato'}
        self.assertEqual(doppioni(['due.txt'], bocciato, {'due.txt': TESTO}, {'uno': TESTO}), [])
        partito = {'uno': APPROVATO, 'due': 'avviato 2026-12-02 10:00:00'}
        self.assertEqual(doppioni(['due.txt'], partito, {'due.txt': TESTO}, {'uno': TESTO}), [])


if __name__ == '__main__':
    unittest.main()
