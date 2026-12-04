"""Regole dei rami su GitHub: cosa si toglie e con quale etichetta."""
import unittest

from tools import pulizia_rami_remoti_regole as regole


def pr(ramo, stato):
    return {"number": 1, "headRefName": ramo, "state": stato, "closedAt": "2020-01-01T00:00:00Z", "mergedAt": None}


class RegoleTest(unittest.TestCase):
    def test_candidati(self):
        self.assertTrue(regole.candidato("archivio/s1", set()))
        self.assertTrue(regole.candidato("ai-house/s1", set()))
        self.assertFalse(regole.candidato("ai-house/s1", {"ai-house/s1"}))
        for ramo in ("main", "sviluppo", "claude/altro"):
            self.assertFalse(regole.candidato(ramo, set()))

    def test_copia_di_sicurezza(self):
        self.assertIn("copia", regole.motivo_per_togliere("archivio/s1", 0, [], ""))

    def test_pr_chiusa(self):
        motivo = regole.motivo_per_togliere("ai/tema", 0, [pr("ai/tema", "CLOSED")], "")
        self.assertIn("chiusa", motivo)

    def test_pr_aperta_o_unita_resta(self):
        for stato in ("OPEN", "MERGED"):
            self.assertIsNone(regole.motivo_per_togliere("ai-house/s1", 999, [pr("ai-house/s1", stato)], ""))

    def test_senza_pr_solo_casa_e_fermo(self):
        self.assertIsNone(regole.motivo_per_togliere("ai-house/s1", 47, [], ""))
        self.assertIn("nessuna PR", regole.motivo_per_togliere("ai-house/s1", 49, [], ""))
        self.assertIsNone(regole.motivo_per_togliere("ai/tema", 999, [], ""))

    def test_citato_in_fila_resta(self):
        self.assertIsNone(regole.motivo_per_togliere("ai-house/s1", 999, [], "riprendi ai-house/s1"))

    def test_nome_tag(self):
        self.assertEqual(regole.nome_tag("archivio/s1"), "archivio/s1")
        self.assertEqual(regole.nome_tag("ai-house/s1"), "archivio/s1")
        self.assertEqual(regole.nome_tag("ai/tema"), "archivio/ai/tema")


if __name__ == "__main__":
    unittest.main()
