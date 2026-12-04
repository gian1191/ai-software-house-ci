"""Lo stesso errore per due cicli (sessione 142845: 6 cicli su union-attr) fa chiedere il file intero."""
import unittest
from pathlib import Path

from tools import errori_ripetuti

ERRORE = 'tools/rilancio_utile.py:82: error: Item "None" of "str | None" has no attribute "lower"  [union-attr]\n'


class AggancioErroriRipetuti(unittest.TestCase):
    def test_due_cicli_uguali_chiedono_il_file_intero(self):
        storico = [errori_ripetuti.firma(ERRORE.replace(":82:", ":80:")), errori_ripetuti.firma(ERRORE)]
        file = errori_ripetuti.ripetuti(storico, 2)
        self.assertEqual(file, ["tools/rilancio_utile.py"])
        self.assertIn("tools/rilancio_utile.py", errori_ripetuti.istruzione(file))

    def test_un_solo_ciclo_niente(self):
        self.assertEqual(errori_ripetuti.ripetuti([errori_ripetuti.firma(ERRORE)], 2), [])

    def test_orchestrator_la_usa(self):
        src = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")
        self.assertIn("errori_ripetuti.ripetuti(firme, 2)", src)


if __name__ == "__main__":
    unittest.main()
