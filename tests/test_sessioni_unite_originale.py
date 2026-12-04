import unittest

from tools import sessioni_unite


def sess(nome, task, last, status, project="P"):
    return {"session": nome, "task": task, "last": last, "started": last - 10, "status": status, "outcome": None, "project": project}


class TestSessioniUniteOriginale(unittest.TestCase):
    def test_ordini_rifatti_si_uniscono(self):
        """Due sessioni con stesso ORDINE ORIGINALE si fondono, resta la più recente."""
        task1 = "SPIEGAZIONE SEMPLICE: A\n\nORDINE ORIGINALE DELLA PR 1 (rifallo):\n**Obiettivo:** fai X"
        task2 = "SPIEGAZIONE SEMPLICE: B\n\nORDINE ORIGINALE DELLA PR 1 (rifallo):\n**Obiettivo:** fai X"
        
        out = sessioni_unite.unisci([
            sess("sessione1", task1, 100, "interrotta"),
            sess("sessione2", task2, 200, "approvata")
        ])
        
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["session"], "sessione2")
        self.assertIn("storico", out[0])
        self.assertEqual(len(out[0]["storico"]), 1)
        self.assertEqual(out[0]["storico"][0]["session"], "sessione1")
        self.assertEqual(out[0]["storico"][0]["status"], "interrotta")

    def test_ordine_originale_diverso_resta_separato(self):
        """ORDINE ORIGINALE con PR diversa genera chiave diversa."""
        task1 = "SPIEGAZIONE SEMPLICE: A\n\nORDINE ORIGINALE DELLA PR 1 (rifallo):\n**Obiettivo:** fai X"
        task3 = "SPIEGAZIONE SEMPLICE: C\n\nORDINE ORIGINALE DELLA PR 2 (rifallo):\n**Obiettivo:** fai Y"
        
        out = sessioni_unite.unisci([
            sess("sessione1", task1, 100, "interrotta"),
            sess("sessione3", task3, 300, "approvata")
        ])
        
        self.assertEqual(len(out), 2)
        self.assertNotIn("storico", out[0])
        self.assertNotIn("storico", out[1])

    def test_senza_ordine_originale_comportamento_originale(self):
        """Senza ORDINE ORIGINALE si usa la logica attuale (testo intero)."""
        task4 = "SPIEGAZIONE SEMPLICE: D\n\nNessun marcatore qui"
        task4b = "SPIEGAZIONE SEMPLICE: E\n\nNessun marcatore qui"
        
        out = sessioni_unite.unisci([
            sess("sessione4", task4, 400, "finita"),
            sess("sessione4b", task4b, 500, "finita")
        ])
        
        self.assertEqual(len(out), 2)
        self.assertNotIn("storico", out[0])
        self.assertNotIn("storico", out[1])

    def test_misto_tre_sessioni(self):
        """Test combinato: 4 sessioni -> 3 risultati (1 fusa + 2 separate)."""
        task1 = "SPIEGAZIONE SEMPLICE: A\n\nORDINE ORIGINALE DELLA PR 1 (rifallo):\n**Obiettivo:** fai X"
        task2 = "SPIEGAZIONE SEMPLICE: B\n\nORDINE ORIGINALE DELLA PR 1 (rifallo):\n**Obiettivo:** fai X"
        task3 = "SPIEGAZIONE SEMPLICE: C\n\nORDINE ORIGINALE DELLA PR 2 (rifallo):\n**Obiettivo:** fai Y"
        task4 = "SPIEGAZIONE SEMPLICE: D\n\nNessun marcatore qui"
        
        out = sessioni_unite.unisci([
            sess("sessione1", task1, 100, "interrotta"),
            sess("sessione2", task2, 200, "approvata"),
            sess("sessione3", task3, 300, "approvata"),
            sess("sessione4", task4, 400, "finita"),
        ])
        
        self.assertEqual(len(out), 3)
        
        fuse = [s for s in out if "storico" in s]
        self.assertEqual(len(fuse), 1)
        fusa = fuse[0]
        self.assertEqual(fusa["session"], "sessione2")
        self.assertEqual(len(fusa["storico"]), 1)
        self.assertEqual(fusa["storico"][0]["session"], "sessione1")
        
        altre = [s for s in out if "storico" not in s]
        self.assertEqual(len(altre), 2)
        sessioni_nomi = {s["session"] for s in altre}
        self.assertEqual(sessioni_nomi, {"sessione3", "sessione4"})


if __name__ == "__main__":
    unittest.main()
