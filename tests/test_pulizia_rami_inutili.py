import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_inutili as pri


def g(cartella, *a, env=None):
    subprocess.run(["git", *a], cwd=cartella, check=True, capture_output=True, env=env)


def rami(cartella):
    return subprocess.run(["git", "branch"], cwd=cartella, capture_output=True, text=True).stdout


def iso(ore_fa):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ore_fa * 3600))


class UnitiTest(unittest.TestCase):
    def test_unito_dalla_casa_riconosce_nome_e_numero(self):
        unioni = {380: ("Ai-Software-House-1", 2000)}
        self.assertTrue(pri.unito_dalla_casa("ai-house/Ai-Software-House-1", 1000, unioni))
        self.assertTrue(pri.unito_dalla_casa("ai/pr-380", 1000, unioni))

    def test_ramo_aggiornato_dopo_l_unione_non_e_unito(self):
        unioni = {380: ("Ai-Software-House-1", 2000)}
        self.assertFalse(pri.unito_dalla_casa("ai-house/Ai-Software-House-1", 3000, unioni))
        self.assertFalse(pri.unito_dalla_casa("ai/pr-380", 3000, unioni))

    def test_altro_ramo_non_e_unito(self):
        self.assertFalse(pri.unito_dalla_casa("ai-house/altro", 1, {380: ("Ai-Software-House-1", 2000)}))

    def test_chiusa_non_unita(self):
        pr = [{"number": 5, "state": "CLOSED", "headRefName": "ai-house/x", "closedAt": iso(30), "mergedAt": None}]
        chiusa, ore, aperta = pri.chiusa_non_unita_da("ai-house/x", pr)
        self.assertTrue(chiusa)
        self.assertFalse(aperta)
        self.assertGreater(ore, 29)

    def test_pr_aperta_blocca(self):
        pr = [{"number": 5, "state": "CLOSED", "headRefName": "ai-house/x", "closedAt": iso(30), "mergedAt": None},
              {"number": 6, "state": "OPEN", "headRefName": "ai-house/x", "closedAt": None, "mergedAt": None}]
        self.assertTrue(pri.chiusa_non_unita_da("ai-house/x", pr)[2])

    def test_ai_pr_si_lega_al_numero(self):
        pr = [{"number": 380, "state": "CLOSED", "headRefName": "ai-house/y", "closedAt": iso(30), "mergedAt": None}]
        self.assertTrue(pri.chiusa_non_unita_da("ai/pr-380", pr)[0])
        self.assertFalse(pri.chiusa_non_unita_da("ai/pr-381", pr)[0])


class PassoTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        base = Path(self.t.name)
        self.c = base / "c"
        self.c.mkdir()
        for cmd in (["init", "-q", "-b", "main", "--bare", str(base / "o.git")],
                    ["init", "-q", "-b", "main"],
                    ["remote", "add", "origin", str(base / "o.git")],
                    ["config", "user.email", "a@b.c"],
                    ["config", "user.name", "t"]):
            g(self.c if cmd[0] != "init" or "--bare" not in cmd else base, *cmd)
        (self.c / "a").write_text("1")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "uno")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        self.pr: list[dict] | None = []
        for p in (mock.patch.object(pri.locali, "_sessione_viva", return_value=False),
                  mock.patch.object(pri, "ordini_in_fila", return_value="")):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.t.cleanup()

    def punta(self, ramo):
        return subprocess.run(["git", "rev-parse", ramo], cwd=self.c, capture_output=True, text=True, check=True).stdout.strip()

    def pr_chiusa(self, ore, stato="CLOSED"):
        """La richiesta di ai-house/x, che ha visto il ramo com'è adesso."""
        self.pr = [{"number": 9, "headRefOid": self.punta("ai-house/x"), "state": stato, "headRefName": "ai-house/x", "closedAt": iso(ore), "mergedAt": None}]

    def esegui(self, cmd, **kw):
        if cmd[0] == "gh":
            if self.pr is None:
                return subprocess.CompletedProcess(cmd, 1, "", "errore")
            return subprocess.CompletedProcess(cmd, 0, json.dumps(self.pr), "")
        return subprocess.run(cmd, **kw)

    def ramo_vecchio(self, nome, file="b", ore=48):
        """Ramo con un commit proprio, vecchio di `ore` ore."""
        data = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - ore * 3600))
        g(self.c, "checkout", "-q", "-b", nome, "main")
        (self.c / file).write_text(nome)
        g(self.c, "add", ".")
        env = {**os.environ, "GIT_COMMITTER_DATE": data, "GIT_AUTHOR_DATE": data}
        g(self.c, "commit", "-qm", f"lavoro {nome}", env=env)
        g(self.c, "checkout", "-q", "main")

    def unione_in_main(self, numero, nome):
        g(self.c, "commit", "-q", "--allow-empty", "-m", f"Unione PR {numero} ({nome})")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        g(self.c, "fetch", "-q", "origin")

    def passo(self, applica=True):
        g(self.c, "fetch", "-q", "origin")
        return pri.passo(self.c, esegui=self.esegui, applica=applica)

    def test_toglie_ramo_unito_dalla_casa_anche_con_main_cambiato(self):
        self.ramo_vecchio("ai-house/Ai-Software-House-1", file="a")  # tocca lo stesso file: l'unione darebbe conflitto
        (self.c / "a").write_text("2")
        g(self.c, "commit", "-qam", "dopo")
        self.unione_in_main(7, "Ai-Software-House-1")
        righe = self.passo()
        self.assertNotIn("Ai-Software-House-1", rami(self.c))
        self.assertTrue(any("Cancellato il ramo locale ai-house/Ai-Software-House-1" in r for r in righe))

    def test_toglie_ramo_con_pr_chiusa_da_tempo(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        self.passo()
        self.assertNotIn("ai-house/x", rami(self.c))
        self.assertEqual(self.punta("archivio/ai-house/x"), self.pr[0]["headRefOid"])  # B91: la copia c'è

    def altro_commit(self):
        """Un commit in più, con una data fissa e lontana: la prova non dipende dall'orologio."""
        data = "2001-01-01T00:00:00"
        g(self.c, "checkout", "-q", "ai-house/x")
        g(self.c, "commit", "-q", "--allow-empty", "-m", "ancora", env={**os.environ, "GIT_COMMITTER_DATE": data})
        g(self.c, "checkout", "-q", "main")

    def test_ramo_con_lavoro_che_la_richiesta_non_ha_visto_resta(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        self.altro_commit()
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("ha lavoro che la richiesta non ha visto" in r and "ai-house/x" in r for r in righe), righe)

    def test_ramo_rimasto_indietro_rispetto_alla_richiesta_si_toglie(self):
        self.ramo_vecchio("ai-house/x")
        prima = self.punta("ai-house/x")
        self.altro_commit()
        self.pr_chiusa(30)
        g(self.c, "branch", "-f", "ai-house/x", prima)
        self.passo()
        self.assertNotIn("ai-house/x", rami(self.c))

    def test_se_non_si_sa_cosa_ha_visto_la_richiesta_il_ramo_resta(self):
        self.ramo_vecchio("ai-house/x")
        for visto in (None, "0" * 39 + "1"):  # gh non lo dice; oppure un commit che qui non c'è
            self.pr_chiusa(30)
            self.pr[0]["headRefOid"] = visto
            righe = self.passo()
            self.assertIn("ai-house/x", rami(self.c))
            self.assertTrue(any("non so che lavoro ha visto" in r for r in righe), righe)

    def test_una_copia_di_prima_non_si_sovrascrive(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        punta, prima = self.punta("ai-house/x"), self.punta("main")
        g(self.c, "tag", "archivio/ai-house/x", "main")
        self.passo()
        self.assertEqual(self.punta("archivio/ai-house/x"), prima)
        self.assertEqual(self.punta(f"archivio/ai-house/x-{punta[:8]}"), punta)

    def test_senza_un_nome_libero_per_la_copia_il_ramo_resta(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        for nome in ("archivio/ai-house/x", f"archivio/ai-house/x-{self.punta('ai-house/x')[:8]}"):
            g(self.c, "tag", nome, "main")
        self.passo()
        self.assertIn("ai-house/x", rami(self.c))

    def test_lascia_pr_chiusa_da_poco(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(1)
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("PR chiusa da poco" in r and "ai-house/x" in r for r in righe))

    def test_lascia_pr_aperta(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(0, "OPEN")
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("PR aperta o unita" in r for r in righe))

    def test_lascia_ramo_senza_pr_con_lavoro_non_in_main(self):
        self.ramo_vecchio("ai-house/x")
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("senza PR" in r for r in righe))

    def test_lascia_ramo_recente(self):
        self.ramo_vecchio("ai-house/x", ore=1)
        self.pr_chiusa(30)
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("lavoro recente" in r for r in righe))

    def test_lascia_con_sessione_viva(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        with mock.patch.object(pri.locali, "_sessione_viva", return_value=True):
            righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("sessione viva" in r for r in righe))

    def test_lascia_se_ordine_in_fila_lo_cita(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        with mock.patch.object(pri, "ordini_in_fila", return_value="riprendi ai-house/x"):
            self.passo()
        self.assertIn("ai-house/x", rami(self.c))

    def test_gh_non_risponde_tocca_solo_gli_uniti(self):
        self.ramo_vecchio("ai-house/x")
        self.pr = None
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("gh non risponde" in r for r in righe))

    def test_ignora_rami_con_altri_prefissi(self):
        self.ramo_vecchio("feature/x")
        self.pr = [{"number": 9, "state": "CLOSED", "headRefName": "feature/x", "closedAt": iso(30), "mergedAt": None}]
        self.passo()
        self.assertIn("feature/x", rami(self.c))

    def test_cartella_non_pulita_resta(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        cartella = Path(self.t.name) / "wt"
        g(self.c, "worktree", "add", "-q", str(cartella), "ai-house/x")
        (cartella / "sporco").write_text("x")
        righe = self.passo()
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any("cartella non pulita" in r for r in righe))

    def test_cartella_pulita_viene_tolta_col_ramo(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        cartella = Path(self.t.name) / "wt"
        g(self.c, "worktree", "add", "-q", str(cartella), "ai-house/x")
        self.passo()
        self.assertFalse(cartella.exists())
        self.assertNotIn("ai-house/x", rami(self.c))

    def test_senza_applica_non_cancella(self):
        self.ramo_vecchio("ai-house/x")
        self.pr_chiusa(30)
        righe = self.passo(applica=False)
        self.assertIn("ai-house/x", rami(self.c))
        self.assertTrue(any(r.startswith("Toglierei il ramo ai-house/x") for r in righe))


if __name__ == "__main__":
    unittest.main()
