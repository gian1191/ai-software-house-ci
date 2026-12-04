import time
import unittest

from orchestrator import is_frontend_task


class TestSonarRegexNomiFile(unittest.TestCase):
    def test_nome_di_file_non_conta(self):
        self.assertFalse(is_frontend_task("correggi la riga in foglio.css e in pagina.html"))

    def test_testo_lungo_senza_file_e_veloce(self):
        inizio = time.time()
        is_frontend_task("a." * 20000)
        self.assertLess(time.time() - inizio, 2)


if __name__ == "__main__":
    unittest.main()
