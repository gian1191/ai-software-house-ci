import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import ricrea_cartella_lavoro as r


def finto(codici, ramo_attuale="b"):
    comandi = []

    def lancia(_cartella, *lista, **_):
        comandi.append(lista)
        for chiave, codice in codici.items():
            if chiave in " ".join(lista):
                return SimpleNamespace(returncode=codice, stdout="")
        return SimpleNamespace(returncode=0, stdout=ramo_attuale)

    return lancia, comandi


class RicreaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.progetto = Path(self.tmp.name)
        self.cartella = self.progetto / "wt"

    def test_presente(self):
        (self.cartella / ".git").mkdir(parents=True)
        lancia, comandi = finto({})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "presente")
        self.assertFalse([c for c in comandi if "add" in c or "prune" in c])

    def test_git_rotto_si_ricrea(self):
        (self.cartella / ".git").mkdir(parents=True)
        lancia, comandi = finto({"--abbrev-ref": 128})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "ricreata")
        self.assertTrue((self.progetto / "wt.rotta" / ".git").exists())
        self.assertTrue([c for c in comandi if "add" in c])

    def test_cartella_sul_ramo_sbagliato_si_ricrea(self):
        (self.cartella / ".git").mkdir(parents=True)
        lancia, comandi = finto({}, ramo_attuale="altra-sessione")
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "ricreata")
        self.assertTrue((self.progetto / "wt.rotta").exists())
        self.assertTrue([c for c in comandi if "add" in c])

    def test_ramo_locale(self):
        lancia, comandi = finto({})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "ricreata")
        add = [c for c in comandi if "add" in c][0]
        self.assertNotIn("-B", add)

    def test_solo_origin(self):
        lancia, comandi = finto({"refs/heads/b": 1})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "ricreata")
        self.assertIn("-b", [c for c in comandi if "add" in c][0])

    def test_nessun_ramo(self):
        lancia, comandi = finto({"rev-parse": 1})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "ramo mancante")
        self.assertFalse([c for c in comandi if "add" in c])

    def test_add_fallisce(self):
        lancia, _ = finto({"add": 1})
        self.assertEqual(r.ricrea(self.progetto, self.cartella, "b", lancia), "errore")

    def test_frasi(self):
        self.assertIn("ricreata", r.frase("ricreata", "S").replace("l'ho ricreata", "ricreata"))
        self.assertIn("riparto da zero", r.frase("ramo mancante", "S"))
        self.assertIn("non sono riuscito", r.frase("errore", "S"))
        self.assertEqual(r.frase("presente", "S"), "")


if __name__ == "__main__":
    unittest.main()
