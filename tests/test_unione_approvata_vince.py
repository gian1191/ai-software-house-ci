import unittest

from tools import sessioni_unite


def _s(nome: str, status: str, last: int) -> dict:
    return {"session": nome, "status": status, "last": last, "started": last, "task": "stesso ordine", "project": "p"}


class TestApprovataVince(unittest.TestCase):
    def test_l_approvata_resta_anche_se_c_e_una_non_approvata_piu_recente(self):
        voci = sessioni_unite.unisci([_s("a", "approvata", 1), _s("b", "non approvata", 2)])
        self.assertEqual([v["session"] for v in voci], ["a"])
        self.assertEqual([v["session"] for v in voci[0]["storico"]], ["b"])

    def test_quella_in_corso_resta(self):
        voci = sessioni_unite.unisci([_s("a", "non approvata", 5), _s("b", "in corso", 2)])
        self.assertEqual([v["session"] for v in voci], ["b"])

    def test_due_non_approvate_ne_resta_una(self):
        voci = sessioni_unite.unisci([_s("a", "non approvata", 1), _s("b", "non approvata", 2)])
        self.assertEqual([v["session"] for v in voci], ["b"])


if __name__ == "__main__":
    unittest.main()
