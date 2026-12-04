import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


class TestFilaCasaEtichette(unittest.TestCase):
    def test_nuove_etichette_presenti_e_vecchie_assenti(self):
        js = (OFFICE / "fila_casa.js").read_text(encoding="utf-8")

        # Le tre nuove etichette devono esserci
        self.assertIn('"Finito, da rifare"', js)
        self.assertIn('"Finito, approvato dal Revisore"', js)
        self.assertIn('"Esito non registrato"', js)
        self.assertNotIn('"Finito (senza giudizio)"', js)

        # Le vecchie etichette non devono più esserci
        self.assertNotIn('"Finito e approvato"', js)
        self.assertNotIn('"Finito, non approvato"', js)

    def test_ordine_controlli_inalterato(self):
        """Verifica che l'ordine dei controlli nel codice sia: prima non approvat, poi approvat."""
        js = (OFFICE / "fila_casa.js").read_text(encoding="utf-8")
        # Trova la funzione esito
        m = re.search(r"function esito\([^)]*\)\s*\{([^}]+)\}", js, re.DOTALL)
        self.assertIsNotNone(m, "Funzione esito non trovata")
        corpo = m.group(1)

        # Indice di "non approvat" deve venire prima di "approvat"
        idx_non = corpo.find("non approvat")
        idx_si = corpo.find("approvat")
        self.assertNotEqual(idx_non, -1, "Controllo 'non approvat' assente")
        self.assertNotEqual(idx_si, -1, "Controllo 'approvat' assente")
        self.assertLess(idx_non, idx_si, "L'ordine dei controlli è cambiato: 'non approvat' deve venire prima di 'approvat'")


if __name__ == "__main__":
    unittest.main()
