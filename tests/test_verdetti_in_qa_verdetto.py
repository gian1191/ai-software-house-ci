"""I verdetti del QA vivono in tools/qa_verdetto.py; orchestrator li espone ancora con lo stesso nome."""
import unittest

import orchestrator
from tools import qa_verdetto


class TestVerdettiInQaVerdetto(unittest.TestCase):
    def test_estrae_json_e_liste(self):
        self.assertEqual(qa_verdetto.extract_json('prosa {"approved": true} fine'), {"approved": True})
        self.assertEqual(qa_verdetto.extract_json("niente"), {})
        self.assertEqual(qa_verdetto.extract_list('ecco [1, 2] fatto'), [1, 2])
        self.assertEqual(qa_verdetto.extract_list("niente"), [])

    def test_verdetto_tagliato(self):
        verdetto = qa_verdetto.truncated_verdict('{"approved": true, "feedback": "tutto ok ma')
        self.assertTrue(verdetto["approved"])
        self.assertTrue(verdetto["feedback"].startswith("tutto ok"))

    def test_parse_verdict_con_gravita(self):
        testo = '{"approved": false, "feedback": "x", "issues": [{"gravita": "MEDIO", "problema": "a"}]}'
        verdetto = qa_verdetto.parse_verdict(testo, severities=True)
        self.assertTrue(verdetto["approved"])
        self.assertTrue(verdetto["downgraded"])
        self.assertFalse(qa_verdetto.parse_verdict('{"approved": false, "feedback": "no"}')["approved"])

    def test_prove_del_qa_non_viste(self):
        verdetto = '{"approved": true, "evidence": ["Titolo visto", "Schermata mai vista"]}'
        self.assertEqual(qa_verdetto.missing_evidence(verdetto, "titolo   VISTO nella pagina"), ["Schermata mai vista"])
        self.assertIsNone(qa_verdetto.missing_evidence('{"approved": true}', "qualsiasi cosa"))

    def test_nessuna_modifica(self):
        self.assertTrue(qa_verdetto.declares_no_change("Nessuna modifica necessaria."))
        self.assertFalse(qa_verdetto.declares_no_change("ho scritto che nessuna modifica serve"))
        self.assertFalse(qa_verdetto.declares_no_change(""))

    def test_orchestrator_espone_le_stesse_funzioni(self):
        for nome in ("missing_evidence", "declares_no_change", "NO_CHANGE_RE", "extract_json", "extract_list", "truncated_verdict", "parse_verdict", "BLOCKING", "SEVERITY_RE"):
            self.assertIs(getattr(orchestrator, nome), getattr(qa_verdetto, nome), nome)


if __name__ == "__main__":
    unittest.main()
