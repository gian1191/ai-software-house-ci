import unittest

from tools.risposta_file_intero import leggi_file_interi


class RispostaFileInteroTest(unittest.TestCase):
    def test_due_file(self):
        testo = "FILE: a/x.py\n```python\nx = 1\n```\n### b/y.py\n```\ny = 2\n```\n"
        self.assertEqual(leggi_file_interi(testo), [("a/x.py", "x = 1\n"), ("b/y.py", "y = 2\n")])

    def test_chiacchiere_intorno(self):
        testo = "Ecco:\nFILE: a.py\n```\nok\n```\nFatto, grazie."
        self.assertEqual(leggi_file_interi(testo), [("a.py", "ok\n")])

    def test_blocco_troncato_ignorato(self):
        testo = "FILE: a.py\n```\nok\n```\nFILE: b.py\n```\nmanca la chiusura\n"
        self.assertEqual(leggi_file_interi(testo), [("a.py", "ok\n")])

    def test_percorsi_pericolosi_scartati(self):
        testo = "FILE: ../x.py\n```\n1\n```\nFILE: /etc/x\n```\n2\n```\n"
        self.assertEqual(leggi_file_interi(testo), [])

    def test_senza_blocchi(self):
        self.assertEqual(leggi_file_interi("solo parole"), [])


if __name__ == "__main__":
    unittest.main()
