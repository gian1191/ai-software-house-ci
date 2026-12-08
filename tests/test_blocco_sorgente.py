"""Prove dell'aiutante tests/blocco_sorgente.py."""
import tempfile
import traceback
import unittest
from pathlib import Path

from tests.blocco_sorgente import blocco_che_comincia_con, blocco_finale

SORGENTE = (
    "import os\n"
    "\n"
    "try:\n"
    "    import cosa_che_non_esiste\n"
    "except ImportError:\n"
    "    cosa_che_non_esiste = None\n"
    "\n"
    "\n"
    "def main():\n"
    "    chiamate.append('main')\n"
    "\n"
    "\n"
    'if __name__ == "__main__":\n'
    "    main()\n"
)


class BloccoSorgenteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def scrivi(self, testo: str) -> str:
        percorso = self.dir / "finto.py"
        percorso.write_text(testo)
        return str(percorso)

    @staticmethod
    def riga_dell_errore(codice, spazio) -> int:
        try:
            exec(codice, spazio)
        except Exception as errore:  # noqa: BLE001 - serve solo il numero di riga
            return traceback.extract_tb(errore.__traceback__)[-1].lineno
        raise AssertionError("il blocco avrebbe dovuto lanciare un errore")

    def test_blocco_finale_si_esegue(self):
        chiamate: list = []
        spazio = {"__name__": "__main__", "main": lambda: chiamate.append("x")}
        exec(blocco_finale(self.scrivi(SORGENTE)), spazio)
        self.assertEqual(chiamate, ["x"])

    def test_blocco_finale_non_gira_se_il_nome_non_e_main(self):
        chiamate: list = []
        exec(blocco_finale(self.scrivi(SORGENTE)), {"__name__": "altro", "main": lambda: chiamate.append("x")})
        self.assertEqual(chiamate, [])

    def test_blocco_finale_si_trova_dopo_dieci_righe_in_cima_con_numeri_veri(self):
        percorso = self.scrivi("\n" * 10 + SORGENTE.replace("    main()\n", "    raise RuntimeError('apposta')\n"))
        riga_attesa = Path(percorso).read_text().splitlines().index("    raise RuntimeError('apposta')") + 1
        self.assertEqual(self.riga_dell_errore(blocco_finale(percorso), {"__name__": "__main__"}), riga_attesa)

    def test_blocco_finale_assente(self):
        with self.assertRaises(LookupError) as c:
            blocco_finale(self.scrivi("x = 1\n"))
        self.assertIn("non trovo il blocco", str(c.exception))
        self.assertIn("finto.py", str(c.exception))

    def test_blocco_che_comincia_con_prende_tutta_l_istruzione(self):
        spazio: dict = {}
        exec(blocco_che_comincia_con(self.scrivi(SORGENTE), "try:\n    import cosa_che_non_esiste"), spazio)
        self.assertIsNone(spazio["cosa_che_non_esiste"])

    def test_blocco_che_comincia_con_tiene_i_numeri_di_riga_veri(self):
        percorso = self.scrivi("\n" * 10 + "x = 1\nraise ValueError('apposta')\n")
        self.assertEqual(self.riga_dell_errore(blocco_che_comincia_con(percorso, "raise ValueError"), {}), 12)

    def test_blocco_che_comincia_con_assente(self):
        with self.assertRaises(LookupError) as c:
            blocco_che_comincia_con(self.scrivi(SORGENTE), "while True:")
        self.assertIn("non trovo il blocco", str(c.exception))


if __name__ == "__main__":
    unittest.main()
