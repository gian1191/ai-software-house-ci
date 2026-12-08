import unittest
from types import SimpleNamespace

from tools import pr_chiudi


def finto(fallisce=None):
    chiamati = []

    def esegui(comando, **opzioni):
        chiamati.append(comando)
        return SimpleNamespace(returncode=1 if fallisce and fallisce in comando else 0, stdout="")
    return esegui, chiamati


class ChiudiTest(unittest.TestCase):
    def test_commenta_chiude_e_cancella_il_ramo_in_ordine(self):
        esegui, chiamati = finto()
        ok, testo = pr_chiudi.chiudi(229, "ai-house/vecchio", "già in main", esegui)
        self.assertTrue(ok)
        self.assertEqual([c[:3] for c in chiamati],
                         [["gh", "pr", "comment"], ["gh", "pr", "close"], ["git", "push", "origin"]])
        self.assertEqual(chiamati[0][-1], "Chiusa perché superata: già in main")
        self.assertEqual(chiamati[2], ["git", "push", "origin", "--delete", "refs/heads/ai-house/vecchio"])

    def test_mai_main_ne_rami_altrui(self):
        for ramo in ("main", "master", "feature/x", "ai-houseX", ""):
            esegui, chiamati = finto()
            ok, _ = pr_chiudi.chiudi(1, ramo, "prova", esegui)
            self.assertFalse(ok, ramo)
            self.assertEqual(chiamati, [])

    def test_se_la_chiusura_fallisce_il_ramo_resta(self):
        esegui, chiamati = finto(fallisce="close")
        ok, testo = pr_chiudi.chiudi(5, "ai-house/a", "prova", esegui)
        self.assertFalse(ok)
        self.assertNotIn("--delete", [p for c in chiamati for p in c])


if __name__ == "__main__":
    unittest.main()
