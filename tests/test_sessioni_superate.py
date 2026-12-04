import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import sessioni_superate as sup


def _s(nome, status, last, task="ordine uno"):
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


def _git(codice, uscita):
    def esegui(comando, **_):
        esegui.chiamato = comando
        return SimpleNamespace(returncode=codice, stdout=uscita)

    return esegui


class TestInMainGit(unittest.TestCase):
    def test_nessun_commit_proprio_e_in_main(self):
        self.assertTrue(sup.in_main_git("s1", esegui=_git(0, "- aaa\n- bbb\n")))
        self.assertTrue(sup.in_main_git("s1", esegui=_git(0, "")))

    def test_un_commit_non_in_main_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git(0, "- aaa\n+ bbb\n")))

    def test_errore_di_git_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git(128, "")))

    def _squash(self, sha_pr, codice_gh=0, json_gh=None):
        import json as _json

        def esegui(comando, **_):
            if comando[:2] == ["git", "cherry"]:
                return SimpleNamespace(returncode=0, stdout="+ aaa\n+ bbb\n")
            if comando[:2] == ["git", "rev-parse"]:
                return SimpleNamespace(returncode=0, stdout="abc123\n")
            return SimpleNamespace(returncode=codice_gh, stdout=json_gh if json_gh is not None else _json.dumps([{"headRefOid": sha_pr}]))

        return esegui

    def test_pr_unita_in_squash_con_lo_stesso_ramo_e_in_main(self):
        self.assertTrue(sup.in_main_git("s1", esegui=self._squash("abc123")))

    def test_pr_unita_ma_ramo_andato_avanti_dopo_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("altro")))

    def test_errori_di_github_vogliono_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("abc123", codice_gh=1)))
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("abc123", json_gh="non json")))

    def test_usa_il_ramo_della_casa(self):
        esegui = _git(0, "")
        sup.in_main_git("s1", esegui=esegui)
        self.assertEqual(esegui.chiamato, ["git", "cherry", "origin/main", "ai-house/s1"])


class TestStatiVivi(unittest.TestCase):
    def _con_stato(self, stato):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = Path(tmp.name)
        (runs / "a").mkdir()
        (runs / "a" / "stato-sessione.json").write_text(json.dumps({"stato": stato, "storico": []}), encoding="utf-8")
        return runs

    def test_da_rifare_in_corso_e_spezzata_non_sono_superate(self):
        for stato in ("da rifare", "in corso", "spezzata"):
            runs = self._con_stato(stato)
            voci = sup.superate([_s("a", "non approvata", 1)], lambda n: True, runs_dir=runs)
            self.assertEqual(voci, [], stato)

    def test_non_approvata_senza_ripresa_si_puo_togliere(self):
        runs = self._con_stato("non approvata")
        voci = sup.superate([_s("a", "non approvata", 1)], lambda n: True, runs_dir=runs)
        self.assertEqual(len(voci), 1)

    def test_anche_il_gruppo_dello_stesso_ordine_rispetta_lo_stato(self):
        runs = self._con_stato("da rifare")
        sommari = [_s("a", "non approvata", 1), _s("b", "approvata", 2)]
        self.assertEqual(sup.superate(sommari, lambda n: False, runs_dir=runs), [])


class TestSuperate(unittest.TestCase):
    def test_stesso_ordine_con_approvata_piu_nuova(self):
        voci = sup.superate([_s("a", "non approvata", 1), _s("b", "approvata", 2)], lambda n: False)
        self.assertEqual([v["session"] for v in voci], ["a"])

    def test_codice_gia_in_main(self):
        voci = sup.superate([_s("a", "non approvata", 1, "ordine uno")], lambda n: n == "a")
        self.assertEqual(len(voci), 1)
        self.assertIn("già in main", voci[0]["motivo"])

    def test_ordine_sostituito(self):
        voci = sup.superate([_s("a", "non approvata", 1)], lambda n: False, sostituite={"a"})
        self.assertIn("sostituito", voci[0]["motivo"])

    def test_lavoro_utile_resta(self):
        self.assertEqual(sup.superate([_s("a", "non approvata", 1)], lambda n: False), [])

    def test_mai_in_corso_ne_approvata(self):
        sommari = [_s("a", "in corso", 1, "x"), _s("b", "approvata", 2, "y")]
        self.assertEqual(sup.superate(sommari, lambda n: True, sostituite={"a", "b"}), [])

    def test_gia_chiusa_non_si_rielenca(self):
        self.assertEqual(sup.superate([_s("a", "chiusa", 1)], lambda n: True), [])


if __name__ == "__main__":
    unittest.main()
