"""Ricette per gli errori mypy delle sessioni 093616, 142845 e 185957 del 19/11."""
import unittest
from pathlib import Path

from tools import ricette_mypy

REALI = (
    'tests/test_freno_serie.py:143: error: Name "test_piu_serie_una_sola_fermata" already defined on line 62  [no-redef]\n'
    'tools/rilancio_utile.py:82: error: Item "None" of "str | None" has no attribute "lower"  [union-attr]\n'
    'tools/doppioni_python.py:25: error: Need type annotation for "definizioni"  [var-annotated]\n'
)


class RicetteMypy(unittest.TestCase):
    def test_tre_errori_tre_ricette(self):
        testo = ricette_mypy.istruzione(REALI)
        self.assertIn("test_piu_serie_una_sola_fermata", testo)
        self.assertIn("None", testo)
        self.assertIn("tools/doppioni_python.py riga 25", testo)

    def test_errore_sconosciuto_nessuna_istruzione(self):
        self.assertEqual(ricette_mypy.istruzione('a.py:1: error: boh  [misc]'), "")

    def test_nessun_duplicato(self):
        riga = 'a.py:3: error: Name "f" already defined on line 1  [no-redef]\n'
        self.assertEqual(ricette_mypy.istruzione(riga * 3).count("- "), 1)

    def test_orchestrator_la_usa(self):
        src = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")
        self.assertIn("ricette_mypy.istruzione(", src)


if __name__ == "__main__":
    unittest.main()
