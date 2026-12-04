import unittest

from tools import pr_da_rilavorare, pr_superate_giro

FILA = """# commento
rilavora-pr-300.txt
# rilavora-pr-469.txt (SOSTITUITO il 24/11 da land-messaggi-rifatto/ in ordini piccoli)
rilavora-pr-267-spezzato/1-land.txt
altro/1.txt
"""


class PrDaRilavorareTest(unittest.TestCase):
    def test_numeri_in_carico(self):
        self.assertEqual(pr_da_rilavorare.numeri_in_carico(FILA), {300, 469, 267})

    def test_motivi_citano_l_ordine(self):
        self.assertIn("rilavora-pr-300", pr_da_rilavorare.motivi(FILA)[300])

    def test_senza_ordine_niente(self):
        self.assertEqual(pr_da_rilavorare.motivi("altro/1.txt\n"), {})

    def test_il_giro_la_elenca_se_ha_l_ordine(self):
        elenco = [{"number": 300, "headRefName": "ai-house/x", "isDraft": False},
                  {"number": 301, "headRefName": "ai-house/y", "isDraft": False}]
        esegui = lambda *a, **k: type("R", (), {"returncode": 1, "stdout": "", "stderr": ""})()
        trovate = pr_superate_giro.elenca(elenco, ".", esegui, rilavorazioni=pr_da_rilavorare.motivi(FILA))
        self.assertEqual([t[0] for t in trovate], [300])


if __name__ == "__main__":
    unittest.main()
