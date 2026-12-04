import unittest

from tools import sessione_unica_pagina as pagina


def _s(nome: str, status: str, last: int, task: str = "ordine uno") -> dict:
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


class TestElencoPagina(unittest.TestCase):
    def test_una_voce_per_ordine_con_storico(self):
        sommari = [_s("a", "non approvata", 1), _s("b", "approvata", 2), _s("c", "non approvata", 3), _s("z", "approvata", 4, "altro")]
        voci = pagina.elenco_pagina(sommari, set())
        self.assertEqual([v["session"] for v in voci], ["b", "z"])
        self.assertEqual([v["session"] for v in voci[0]["storico"]], ["a", "c"])
        self.assertNotIn("storico", voci[1])

    def test_senza_ordine_restano_com_erano(self):
        sommari = [{"session": "x", "status": "approvata"}, {"session": "y", "status": "approvata"}]
        self.assertEqual(len(pagina.elenco_pagina(sommari, set())), 2)

    def test_le_scartate_si_vedono_chiuse(self):
        voci = pagina.elenco_pagina([_s("a", "non approvata", 1, "solo")], {"a"})
        self.assertEqual(voci[0]["status"], "chiusa")

    def test_in_ingresso_non_cambia(self):
        sommari = [_s("a", "non approvata", 1), _s("b", "approvata", 2)]
        copia = [dict(s) for s in sommari]
        pagina.elenco_pagina(sommari, set())
        self.assertEqual(sommari, copia)


if __name__ == "__main__":
    unittest.main()
