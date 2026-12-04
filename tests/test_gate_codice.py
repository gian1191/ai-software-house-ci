import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from orchestrator import is_frontend_task  # noqa: E402

APRI = "<" * 7 + " SEARCH"
MEZZO = "=" * 7
CHIUDI = ">" * 7 + " REPLACE"
PAROLA = "c" + "ss"


class TestGateCodice(unittest.TestCase):
    def test_parola_dentro_il_codice_non_conta(self):
        testo = f"Correggi una regola.\n{APRI}\nx = re.sub('{PAROLA}', y)\n{MEZZO}\nx = 1\n{CHIUDI}\n"
        self.assertFalse(is_frontend_task(testo))

    def test_parola_dentro_il_file_di_prove_non_conta(self):
        testo = "Correggi una regola.\n" + "<" * 3 + f"FILE\nassert '{PAROLA}'\n" + "FILE" + ">" * 3 + "\n"
        self.assertFalse(is_frontend_task(testo))

    def test_parola_nelle_frasi_conta_ancora(self):
        self.assertTrue(is_frontend_task("Costruisci una " + "land" + "ing page per il ristorante"))


if __name__ == "__main__":
    unittest.main()
