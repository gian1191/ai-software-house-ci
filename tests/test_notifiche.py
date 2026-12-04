import unittest
import os
import tempfile
from tools.notifiche import aggiungi, lista, non_lette, segna_letta, segna_tutte

class TestNotifiche(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.percorso = os.path.join(self.temp_dir.name, 'notifiche.json')

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_aggiungi_e_lista(self):
        aggiungi(self.percorso, 'finita', 'Sessione finita', 'La sessione è terminata.')
        notifiche = lista(self.percorso)
        self.assertEqual(len(notifiche), 1)
        self.assertEqual(notifiche[0]['tipo'], 'finita')
        self.assertFalse(notifiche[0]['letta'])
        self.assertNotIn('lingua', notifiche[0])

    def test_ordine_dalla_piu_recente(self):
        aggiungi(self.percorso, 'finita', 'Prima', 'Prima notifica.')
        aggiungi(self.percorso, 'errore', 'Seconda', 'Seconda notifica.')
        notifiche = lista(self.percorso)
        self.assertEqual(notifiche[0]['tipo'], 'errore')
        self.assertEqual(notifiche[1]['tipo'], 'finita')

    def test_solo_non_lette(self):
        aggiungi(self.percorso, 'finita', 'Letta', 'Notifica letta.', 'sessione1')
        aggiungi(self.percorso, 'errore', 'Non letta', 'Notifica non letta.', 'sessione2')
        segna_letta(self.percorso, lista(self.percorso)[0]['id'])
        notifiche = lista(self.percorso, solo_non_lette=True)
        self.assertEqual(len(notifiche), 1)
        self.assertEqual(notifiche[0]['tipo'], 'finita')

    def test_segna_letta(self):
        notifica = aggiungi(self.percorso, 'finita', 'Sessione finita', 'La sessione è terminata.')
        self.assertTrue(segna_letta(self.percorso, notifica['id']))
        notifiche = lista(self.percorso)
        self.assertTrue(notifiche[0]['letta'])

    def test_segna_tutte(self):
        aggiungi(self.percorso, 'finita', 'Prima', 'Prima notifica.')
        aggiungi(self.percorso, 'errore', 'Seconda', 'Seconda notifica.')
        contatore = segna_tutte(self.percorso)
        self.assertEqual(contatore, 2)
        notifiche = lista(self.percorso)
        self.assertTrue(all(n['letta'] for n in notifiche))

    def test_id_inesistente(self):
        self.assertFalse(segna_letta(self.percorso, 'id-inesistente'))

    def test_file_rotto(self):
        with open(self.percorso, 'w', encoding='utf-8') as f:
            f.write('{non-json}')
        notifiche = lista(self.percorso)
        self.assertEqual(notifiche, [])

    def test_limite_di_200(self):
        for _ in range(210):
            aggiungi(self.percorso, 'finita', 'Sessione finita', 'La sessione è terminata.')
        notifiche = lista(self.percorso)
        self.assertEqual(len(notifiche), 200)

if __name__ == '__main__':
    unittest.main()

class TestScrittoriInsieme(unittest.TestCase):
    def test_piu_thread_non_perdono_notifiche(self):
        import threading
        import tempfile
        import os
        from tools import notifiche
        with tempfile.TemporaryDirectory() as tmp:
            percorso = os.path.join(tmp, "n.json")
            fili = [threading.Thread(target=lambda: notifiche.aggiungi(percorso, "finita", "t", "x")) for _ in range(20)]
            for f in fili:
                f.start()
            for f in fili:
                f.join()
            self.assertEqual(notifiche.non_lette(percorso), 20)
