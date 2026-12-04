import unittest

from tools import sessione_senza_cartella as s

INT = "o: finito 2026-11-21 10:00:00 ⛔ Interrotta: FileNotFoundError: /runs/x/worktree"


class SessioneSenzaCartellaTest(unittest.TestCase):
    def test_cartella_mancante(self):
        self.assertTrue(s.cartella_mancante("Interrotta: FileNotFoundError: /runs/x/worktree"))
        self.assertFalse(s.cartella_mancante("Interrotta: ValueError"))

    def test_interrotta_una_volta(self):
        self.assertTrue(s.da_rimettere_in_fila("o", ["o: avviato 1", INT]))

    def test_interrotta_due_volte(self):
        self.assertFalse(s.da_rimettere_in_fila("o", ["o: avviato 1", INT, "o: avviato 2", INT], massimo=2))

    def test_gia_approvato(self):
        self.assertFalse(s.da_rimettere_in_fila("o", [INT, "o: finito 3 ✅ approvato"]))

    def test_in_corso(self):
        self.assertFalse(s.da_rimettere_in_fila("o", [INT, "o: avviato 2"]))

    def test_altro_nome(self):
        self.assertFalse(s.da_rimettere_in_fila("p", [INT]))

    def test_motivo(self):
        self.assertIn("Ordine o", s.motivo("o"))


if __name__ == "__main__":
    unittest.main()
