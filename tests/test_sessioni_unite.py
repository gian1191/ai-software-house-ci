import unittest

from tools import sessioni_unite


def sess(nome, task, last, status, project="P"):
    return {"session": nome, "task": task, "last": last, "started": last - 10, "status": status, "outcome": None, "project": project}


class TestSessioniUnite(unittest.TestCase):
    def test_interrotta_poi_approvata_e_una_voce_sola_con_storico(self):
        out = sessioni_unite.unisci([sess("b", "Fai X", 200, "approvata"), sess("a", "Fai X", 100, "interrotta")])
        self.assertEqual([s["session"] for s in out], ["b"])
        self.assertEqual(out[0]["storico"][0]["session"], "a")
        self.assertEqual(out[0]["storico"][0]["status"], "interrotta")

    def test_lavori_diversi_restano_separati(self):
        out = sessioni_unite.unisci([sess("a", "Fai X", 1, "approvata"), sess("b", "Fai Y", 2, "approvata"),
                                     sess("c", "Fai X", 3, "approvata", project="Altro")])
        self.assertEqual(len(out), 3)
        self.assertNotIn("storico", out[0])

    def test_senza_ordine_scritto_non_si_unisce(self):
        out = sessioni_unite.unisci([sess("a", "", 1, "finita"), sess("b", "", 2, "finita")])
        self.assertEqual(len(out), 2)


if __name__ == "__main__":
    unittest.main()
