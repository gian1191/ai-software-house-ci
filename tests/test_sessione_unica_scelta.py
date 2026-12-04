import unittest

from tools import sessione_unica


def _s(nome: str, status: str, last: int) -> dict:
    return {"session": nome, "status": status, "last": last, "started": last}


class TestScelta(unittest.TestCase):
    def test_stato_di(self):
        self.assertEqual(sessione_unica.stato_di({"status": "rilanciata"}), "in corso")
        self.assertEqual(sessione_unica.stato_di({"status": "approvata"}), "approvata")
        self.assertEqual(sessione_unica.stato_di({"status": "x", "approved": True}), "approvata")
        self.assertEqual(sessione_unica.stato_di({"status": "chiusa"}), "scartata")
        self.assertEqual(sessione_unica.stato_di({"status": "errore"}), "non approvata")

    def test_l_approvata_vince_sulla_non_approvata_piu_recente(self):
        gruppo = [_s("a", "non approvata", 1), _s("b", "approvata", 2), _s("c", "non approvata", 3)]
        self.assertEqual(sessione_unica.scegli(gruppo)["session"], "b")

    def test_in_corso_vince_su_tutto(self):
        gruppo = [_s("a", "approvata", 5), _s("b", "in corso", 2)]
        self.assertEqual(sessione_unica.scegli(gruppo)["session"], "b")

    def test_solo_non_approvate_resta_la_piu_recente(self):
        gruppo = [_s("a", "non approvata", 1), _s("b", "non approvata", 2)]
        self.assertEqual(sessione_unica.scegli(gruppo)["session"], "b")


if __name__ == "__main__":
    unittest.main()
