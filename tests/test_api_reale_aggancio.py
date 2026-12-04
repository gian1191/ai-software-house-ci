"""Il Developer riceve i nomi veri dei moduli citati dagli errori mypy (sessioni bocciate del 19/11)."""
import re
import unittest
from pathlib import Path

from tools import api_reale_moduli

RADICE = Path(__file__).resolve().parent.parent
ORCHESTRATOR = (RADICE / "orchestrator.py").read_text(encoding="utf-8")

# Errori veri della sessione 142845: il modello chiamava funzioni che non esistono.
ERRORI_REALI = (
    'tools/pulizia_rami_pr_chiusa.py:90: error: Module "tools.pulizia_rami_inutili" has no attribute '
    '"giorni_da_chiusura"  [attr-defined]\n'
    'tools/pulizia_rami_pr_chiusa.py:91: error: Module "tools.sessioni_unite" has no attribute '
    '"sessione_viva_per_ramo"  [attr-defined]\n'
)


class AggancioApiReale(unittest.TestCase):
    def test_orchestrator_aggiunge_l_istruzione_precisa(self):
        self.assertRegex(ORCHESTRATOR, r"api_reale_moduli\.istruzione\(state\[\"feedback\"\], worktree\)")
        # L'import sta in una riga con altri moduli: basta che il nome sia importato da tools.
        self.assertTrue(re.search(r"^from tools import [^\n]*\bapi_reale_moduli\b", ORCHESTRATOR, re.MULTILINE))

    def test_errori_reali_danno_nomi_veri(self):
        testo = api_reale_moduli.istruzione(ERRORI_REALI, RADICE)
        self.assertIn("tools.pulizia_rami_inutili", testo)
        self.assertIn("SOLO questi nomi", testo)
        self.assertNotIn("giorni_da_chiusura,", testo)

    def test_senza_errori_di_modulo_nessuna_istruzione(self):
        self.assertEqual(api_reale_moduli.istruzione("Lint superato", RADICE), "")


if __name__ == "__main__":
    unittest.main()
