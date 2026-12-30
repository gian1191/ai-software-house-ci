import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import sessioni_superate_giro as giro


def _s(nome, status, last, task="ordine uno"):
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


class Finto:
    def __init__(self, pr_aperta=None, chiusura_ok=True):
        self.chiamate = []
        self.pr_aperta = pr_aperta
        self.chiusura_ok = chiusura_ok

    def __call__(self, comando, **_):
        self.chiamate.append(comando)
        if comando[:3] == ["gh", "pr", "list"]:
            uscita = json.dumps([{"number": self.pr_aperta}] if self.pr_aperta else [])
            return SimpleNamespace(returncode=0, stdout=uscita)
        if comando[:3] == ["gh", "pr", "close"]:
            return SimpleNamespace(returncode=0 if self.chiusura_ok else 1, stdout="")
        if comando[:2] == ["git", "for-each-ref"]:
            return SimpleNamespace(returncode=0, stdout="c1\n")
        if comando[:2] == ["git", "ls-remote"]:  # il ramo e la sua copia ci sono già, allo stesso commit
            return SimpleNamespace(returncode=0, stdout=f"c1\t{comando[-1]}\n")
        return SimpleNamespace(returncode=0, stdout="")


class TestGiro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        for nome in ("a", "b"):
            (self.runs / nome).mkdir()
        self.sommari = [_s("a", "non approvata", 1, "uno"), _s("b", "non approvata", 2, "due")]

    def tearDown(self):
        self.tmp.cleanup()

    def test_senza_applica_non_cambia_niente(self):
        finto = Finto()
        r = giro.giro(self.runs, self.sommari, lambda n: n == "a", adesso="20261116", esegui=finto)
        self.assertEqual([v["session"] for v in r["da_togliere"]], ["a"])
        self.assertEqual([v["session"] for v in r["restano"]], ["b"])
        self.assertEqual(finto.chiamate, [])
        self.assertTrue((self.runs / "a").is_dir())

    def test_applica_chiude_pr_cancella_ramo_e_sposta_nel_cestino(self):
        finto = Finto(pr_aperta=7)
        r = giro.giro(self.runs, self.sommari, lambda n: n == "a", adesso="20261116", applica=True, esegui=finto)
        self.assertEqual(r["spostate"], ["a"])
        self.assertTrue((self.runs / "cestino-sessioni" / "20261116" / "a").is_dir())
        self.assertTrue((self.runs / "b").is_dir())
        self.assertIn(["gh", "pr", "close", "7", "--comment", "Sessione superata: non approvata, il suo codice è già in main."], finto.chiamate)
        self.assertIn(["git", "branch", "-D", "ai-house/a"], finto.chiamate)
        self.assertIn(["git", "push", "origin", "--delete", "refs/heads/ai-house/a"], finto.chiamate)

    def test_se_la_pr_non_si_chiude_la_sessione_resta(self):
        finto = Finto(pr_aperta=7, chiusura_ok=False)
        r = giro.giro(self.runs, self.sommari, lambda n: n == "a", adesso="20261116", applica=True, esegui=finto)
        self.assertEqual(r["spostate"], [])
        self.assertTrue((self.runs / "a").is_dir())
        self.assertNotIn(["git", "branch", "-D", "ai-house/a"], finto.chiamate)

    def test_non_svuota_mai_il_cestino(self):
        finto = Finto()
        giro.giro(self.runs, self.sommari, lambda n: True, adesso="20261116", applica=True, esegui=finto)
        self.assertTrue((self.runs / "cestino-sessioni" / "20261116" / "ELENCO.txt").is_file())

    def test_rifiuta_rami_non_della_casa(self):
        self.assertFalse(giro._ramo_valido("main"))
        self.assertFalse(giro._ramo_valido("altro/x"))
        self.assertTrue(giro._ramo_valido("ai-house/x"))


if __name__ == "__main__":
    unittest.main()


class TestDaQuanto(unittest.TestCase):
    def test_scrive_da_quanto_solo_se_ferma_da_molto(self):
        ora = 100 * 86400
        self.assertEqual(giro._da_quanto({"last": ora - 8 * 86400}, ora), " (ferma da 8 giorni)")
        self.assertEqual(giro._da_quanto({"last": ora - 2 * 86400}, ora), "")
        self.assertEqual(giro._da_quanto({}, ora), "")
