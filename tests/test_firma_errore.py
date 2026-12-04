import json
import unittest
from pathlib import Path

from tools import firma_errore

RUNS = Path(__file__).resolve().parent.parent / "runs"


def _ev(n):
    return [{"phase": "session_start", "text": "SEARCH non corrisponde"}] + \
           [{"phase": "error", "text": "SEARCH non corrisponde al codice"} for _ in range(n)]


class FirmaErroreTest(unittest.TestCase):
    def test_conta_e_ignora_session_start(self):
        self.assertEqual(firma_errore.firma_sessione(_ev(3)), {"SEARCH": 3})

    def test_soglia(self):
        self.assertFalse(firma_errore.da_fermare(_ev(5)))
        self.assertTrue(firma_errore.da_fermare(_ev(6)))

    def test_serie(self):
        self.assertFalse(firma_errore.serie_da_fermare([True]))
        self.assertFalse(firma_errore.serie_da_fermare([True, False]))
        self.assertTrue(firma_errore.serie_da_fermare([False, True, True]))

    def test_storico_nessuna_approvata_fermata(self):
        """Sui dati reali, se ci sono, nessuna sessione approvata deve essere fermata."""
        for cartella in sorted(RUNS.glob("Ai-Software-House-20261120*")):
            f = cartella / "events.jsonl"
            if not f.is_file():
                continue
            eventi = []
            for riga in f.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    eventi.append(json.loads(riga))
                except ValueError:
                    pass
            fine = [e for e in eventi if e.get("phase") == "session_end"]
            if fine and fine[-1].get("outcome") == "approved":
                self.assertLess(firma_errore.firma_sessione(eventi)["SEARCH"], 10, cartella.name)


if __name__ == "__main__":
    unittest.main()
