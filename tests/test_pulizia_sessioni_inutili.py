import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import pulizia_sessioni_inutili as inutili

ADESSO = 1_800_000_000.0


def sessione(nome, task="Ordine uno", status="non approvata", ore=10, **altro):
    return {"session": nome, "project": "p", "task": task, "status": status, "last": ADESSO - ore * 3600, "started": ADESSO - ore * 3600, **altro}


def fatti_da(tabella):
    base = {"ramo": "", "rif": "", "sha": "", "cartella": False, "in_main": False}
    return lambda nome: {**base, "ramo": "ai-house/" + nome, **tabella.get(nome, {})}


def esito(codice=0, uscita=""):
    return subprocess.CompletedProcess([], codice, uscita, "")


class PuliziaSessioniInutiliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        (self.cwd / "runs").mkdir()

    def cartella(self, nome):
        (self.cwd / "runs" / nome).mkdir(parents=True, exist_ok=True)

    def toglie(self, sommari, tabella=None, pr=(), **kw):
        voci, vecchie = inutili.da_togliere(sommari, fatti_da(tabella or {}), set(pr), self.cwd / "runs", ADESSO, **kw)
        return {v["session"]: v["motivo"] for v in voci}, vecchie

    def test_senza_cartella_ne_ramo_si_toglie(self):
        voci, _ = self.toglie([sessione("a")])
        self.assertIn("senza cartella né ramo", voci["a"])

    def test_ramo_gia_in_main_si_toglie(self):
        voci, _ = self.toglie([sessione("a")], {"a": {"rif": "refs/heads/x", "sha": "1", "in_main": True}})
        self.assertIn("main non abbia già", voci["a"])

    def test_ramo_con_lavoro_non_in_main_resta_e_se_vecchio_si_scrive(self):
        tabella = {"a": {"rif": "refs/heads/x", "sha": "1"}, "b": {"rif": "refs/heads/y", "sha": "2"}}
        voci, vecchie = self.toglie([sessione("a", ore=24 * 8), sessione("b", "Ordine due")], tabella)
        self.assertEqual(voci, {})
        self.assertEqual([v["session"] for v in vecchie], ["a"])

    def test_mai_approvata_in_corso_recente_pr_aperta_o_processo_vivo(self):
        sommari = [sessione("ok", status="approvata"), sessione("corso", status="in corso"), sessione("nuova", ore=1),
                   sessione("conpr"), sessione("vivo", pid=os.getpid())]
        voci, _ = self.toglie(sommari, pr=["ai-house/conpr"])
        self.assertEqual(voci, {})

    def test_stato_da_rifare_o_spezzata_non_si_tocca(self):
        for nome, stato in (("r", "da rifare"), ("s", "spezzata")):
            self.cartella(nome)
            (self.cwd / "runs" / nome / "stato-sessione.json").write_text(json.dumps({"stato": stato, "storico": []}))
        voci, _ = self.toglie([sessione("r"), sessione("s")])
        self.assertEqual(voci, {})

    def test_stesso_ordine_con_intestazione_diversa_ne_resta_una(self):
        vecchia = sessione("vecchia", "SPIEGAZIONE SEMPLICE: fai la pulizia delle sessioni inutili", ore=30)
        nuova = sessione("nuova", "SPIEGAZIONE SEMPLICE (cosa cambia e perché): fai la pulizia delle sessioni inutili", ore=5)
        voci, _ = self.toglie([vecchia, nuova], {"vecchia": {"rif": "r", "sha": "1"}, "nuova": {"rif": "r", "sha": "2"}})
        self.assertEqual(list(voci), ["vecchia"])
        self.assertIn("doppione", voci["vecchia"])

    def test_ordini_diversi_non_sono_doppioni(self):
        tabella = {"a": {"rif": "r", "sha": "1"}, "b": {"rif": "r", "sha": "2"}}
        voci, _ = self.toglie([sessione("a", "Ordine uno"), sessione("b", "Ordine due")], tabella)
        self.assertEqual(voci, {})

    def test_applica_sposta_nel_cestino_e_registra(self):
        self.cartella("a")
        righe_registro = []
        righe = inutili.passo(self.cwd, "20261122", applica=True, sommari=[sessione("a")], fatti=fatti_da({}),
                              pr_aperte=set(), registra=righe_registro.extend, adesso=ADESSO)
        self.assertFalse((self.cwd / "runs" / "a").exists())
        elenco = (self.cwd / "runs" / "cestino-sessioni" / "20261122" / "ELENCO.txt").read_text(encoding="utf-8")
        self.assertIn("a:", elenco)
        self.assertTrue(righe[0].startswith("Tolgo la sessione a"))
        self.assertEqual(righe_registro, righe)

    def test_senza_applica_non_cambia_niente(self):
        self.cartella("a")
        righe = inutili.passo(self.cwd, "20261122", sommari=[sessione("a")], fatti=fatti_da({}), pr_aperte=set(), adesso=ADESSO)
        self.assertTrue(righe[0].startswith("Toglierei la sessione a"))
        self.assertTrue((self.cwd / "runs" / "a").exists())

    def test_ramo_con_lavoro_non_in_main_non_si_cancella(self):
        self.cartella("a")
        comandi = []

        def finto(cmd, **kw):
            comandi.append(cmd)
            return esito()
        voce = {"session": "a", "motivo": "doppione"}
        nota = inutili._togli(voce, self.cwd, fatti_da({"a": {"rif": "r", "sha": "abc", "in_main": False}}), finto)
        self.assertIn("abc", nota)
        self.assertFalse(any("branch" in c or "--delete" in c for c in comandi))

    def test_ramo_in_main_si_cancella_con_cartella_pulita(self):
        (self.cwd / "runs" / "a" / "worktree").mkdir(parents=True)
        comandi = []

        def finto(cmd, **kw):
            comandi.append(cmd[1:3])
            return esito()
        nota = inutili._togli({"session": "a", "motivo": "m"}, self.cwd,
                              fatti_da({"a": {"rif": "r", "sha": "abc", "in_main": True, "cartella": True}}), finto)
        self.assertIn("abc", nota)
        self.assertIn(["worktree", "remove"], comandi)
        self.assertIn(["branch", "-D"], comandi)

    def test_cartella_con_modifiche_non_si_tocca(self):
        (self.cwd / "runs" / "a" / "worktree").mkdir(parents=True)
        finto = lambda cmd, **kw: esito(0, " M file.py\n") if cmd[1] == "status" else esito()
        nota = inutili._togli({"session": "a", "motivo": "m"}, self.cwd, fatti_da({"a": {"cartella": True}}), finto)
        self.assertIsNone(nota)

    def test_cartella_rotta_o_su_altro_ramo_si_toglie_senza_guardare_le_modifiche(self):
        for testa in (esito(128, ""), esito(0, "ai-house/altra\n")):
            (self.cwd / "runs" / "a" / "worktree").mkdir(parents=True, exist_ok=True)
            comandi = []

            def finto(cmd, testa=testa, comandi=comandi, **kw):
                comandi.append(cmd[1:3])
                if cmd[1] == "rev-parse":
                    return testa
                return esito(0, " M file.py\n") if cmd[1] == "status" else esito()
            nota = inutili._togli({"session": "a", "motivo": "m"}, self.cwd,
                                  fatti_da({"a": {"rif": "r", "sha": "abc", "in_main": False, "cartella": True}}), finto)
            self.assertIn("abc", nota)
            self.assertIn(["worktree", "prune"], comandi)
            self.assertNotIn(["branch", "-D"], comandi)

    def test_se_gh_non_risponde_non_tocca_niente(self):
        self.cartella("a")
        righe = inutili.passo(self.cwd, "20261122", applica=True, sommari=[sessione("a")], fatti=fatti_da({}),
                              esegui=lambda cmd, **kw: esito(1), adesso=ADESSO)
        self.assertIn("non tocco", righe[0])
        self.assertTrue((self.cwd / "runs" / "a").exists())


if __name__ == "__main__":
    unittest.main()
