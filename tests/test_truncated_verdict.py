"""Verdetto del QA tagliato a metà dal limite di token."""
import unittest

import orchestrator


class TestTruncatedVerdict(unittest.TestCase):
    def test_approvato_ma_troncato(self):
        text = '```json\n{\n  "approved": true,\n  "feedback": "Tutti i criteri sono soddisfatti: index.html creato e'
        verdict = orchestrator.parse_verdict(text)
        self.assertTrue(verdict["approved"])
        self.assertTrue(verdict["feedback"].endswith("index.html creato e"))

    def test_bocciato_ma_troncato(self):
        verdict = orchestrator.parse_verdict('{"approved": false, "feedback": "Manca la media query nel')
        self.assertFalse(verdict["approved"])
        self.assertIn("media query", verdict["feedback"])

    def test_json_completo_invariato(self):
        verdict = orchestrator.parse_verdict('{"approved": true, "feedback": "ok"}')
        self.assertEqual(verdict, {"approved": True, "feedback": "ok"})

    def test_testo_senza_verdetto_resta_bocciato(self):
        self.assertFalse(orchestrator.parse_verdict("non riesco a decidere")["approved"])


if __name__ == "__main__":
    unittest.main()
