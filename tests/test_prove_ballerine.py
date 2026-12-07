"""Prove ballerine (tools/prove_ballerine.py): trova le prove che possono diventare rosse per caso."""
import tempfile
import unittest
from pathlib import Path

from tools import prove_ballerine as pb

# I pezzi sono spezzati, così questo file non finisce lui stesso nell'elenco delle sospette.
SONNO = "time" + ".sleep"
ADESSO = "datetime" + ".now()"
COMPILA = "exec(" + "compile("
A_CAPO = '"\\' + 'n"'


class Sospette(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        self.tests = self.radice / "tests"
        self.tests.mkdir()

    def scrivi(self, nome, testo):
        (self.tests / nome).write_text(testo)

    def motivi(self):
        return {(s.file, s.riga, s.motivo) for s in pb.sospette(self.tests)}

    def test_attesa_lunga_solo_oltre_due_secondi(self):
        self.scrivi("test_attesa.py", f"import time\n\n{SONNO}(5)\n{SONNO}(2)\n{SONNO}(0.2)\n# {SONNO}(30) commento\n"
                                      f'CODICE = "import time; {SONNO}(30)"\n')
        self.assertEqual(self.motivi(), {("tests/test_attesa.py", 3, pb.ATTESA),
                                         ("tests/test_attesa.py", 7, pb.ATTESA)})

    def test_orologio_vero_senza_orologio_finto(self):
        self.scrivi("test_data.py", f"from datetime import datetime\n\nadesso = {ADESSO}\n")
        self.scrivi("test_finto.py", f"from datetime import datetime\nfrom unittest import mock\n\n"
                                     f"with mock.patch('modulo.datetime') as orologio:\n    x = {ADESSO}\n")
        self.scrivi("test_altro.py", f"import datetime\n\nx = datetime.{ADESSO}\n")
        self.assertEqual(self.motivi(), {("tests/test_data.py", 3, pb.OROLOGIO),
                                         ("tests/test_altro.py", 3, pb.OROLOGIO)})

    def test_righe_contate_con_exec_compile(self):
        self.scrivi("test_righe.py", f"righe = []\n{COMPILA}{A_CAPO} * 33 + 'x = 1', 'f', 'exec'), {{}})\n")
        self.scrivi("test_variabile.py", f"codice = {A_CAPO} * (n - 1) + 'x = 1'\n{COMPILA}codice, 'f', 'exec'), {{}})\n")
        self.scrivi("test_pulito.py", f"{COMPILA}'x = 1', 'f', 'exec'), {{}})\n")
        self.assertEqual(self.motivi(), {("tests/test_righe.py", 2, pb.RIGHE),
                                         ("tests/test_variabile.py", 2, pb.RIGHE)})

    def test_file_pulito_non_e_sospetto(self):
        self.scrivi("test_buono.py", "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_elenco_viene_creato(self):
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n")
        uscita = self.radice / "docs" / "architettura" / "prove-ballerine.md"
        trovate = pb.scrivi_elenco(self.tests, uscita)
        self.assertEqual(len(trovate), 1)
        testo = uscita.read_text()
        self.assertIn("tests/test_attesa.py", testo)
        self.assertIn(pb.ATTESA, testo)
        self.assertIn("python -m tools.prove_ballerine", testo)

    def test_elenco_vuoto_lo_dice(self):
        uscita = self.radice / "prove-ballerine.md"
        self.assertEqual(pb.scrivi_elenco(self.tests, uscita), [])
        self.assertIn("Nessuna prova sospetta", uscita.read_text())


if __name__ == "__main__":
    unittest.main()
