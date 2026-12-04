"""Il titolo della PR non tiene prefissi vietati nemmeno se impilati (caso 163203, 165618, 193852)."""
import unittest

from tools import pr_rifiuto, testo_pr


class TitoloPrefissiImpilati(unittest.TestCase):
    def test_prefissi_impilati_tolti(self):
        t = testo_pr.titolo_pr("Ai-Software-House: SPIEGAZIONE SEMPLICE: la PR 370 non è entrata in main")
        self.assertFalse(t.startswith(testo_pr.PREFISSI))
        self.assertTrue(t.startswith("la PR 370"))

    def test_titolo_di_orchestrator_non_viene_rifiutato(self):
        task = "SPIEGAZIONE SEMPLICE: nell'ufficio un ordine «Finito» può voler dire cose opposte."
        titolo = testo_pr.titolo_con_ordine(None, f"Ai-Software-House: {task[:60]}", "ai-house/x-20261120-193852")
        corpo = testo_pr.corpo_pr("a", "b", "ok")
        self.assertIsNone(pr_rifiuto.motivo_rifiuto(titolo, corpo))


if __name__ == "__main__":
    unittest.main()
