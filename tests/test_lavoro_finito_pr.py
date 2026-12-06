"""Test per tools/lavoro_finito_pr.py."""
import unittest

from tools.lavoro_finito_pr import numeri_pr, segna_pr


class TestLavoroFinitoPr(unittest.TestCase):
    def test_formati_riconosciuti(self):
        for testo in ("PR 310", "PR-310", "PR#310", "pr 310", "ai-house/310-fix"):
            with self.subTest(testo=testo):
                self.assertEqual(numeri_pr(testo), [310])

    def test_unita_e_chiusa_sono_finite(self):
        sessioni = [{"titolo": "Fix PR 310"}, {"titolo": "x", "richiesta": "guarda PR 326"}]
        out = segna_pr(sessioni, {310: "MERGED", 326: "CLOSED"})
        self.assertTrue(all(s["finita"] for s in out))

    def test_aperta_o_assente_resta_invariata(self):
        sessioni = [{"titolo": "PR 340"}, {"titolo": "lavoro generico", "richiesta": None}]
        self.assertEqual(segna_pr(sessioni, {340: "OPEN", 999: "MERGED"}), sessioni)

    def test_originale_non_modificata(self):
        sessione = {"titolo": "PR 1"}
        segna_pr([sessione], {1: "MERGED"})
        self.assertNotIn("finita", sessione)


if __name__ == "__main__":
    unittest.main()
