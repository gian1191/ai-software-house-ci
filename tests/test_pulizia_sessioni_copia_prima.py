"""B90: una sessione superata si toglie solo dopo una copia riletta da origin. Git vero, GitHub finto."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import sessioni_superate_giro as giro

ORDINE = "Aggiungi un pulsante. Il pulsante è rosso e sta in alto."


class CopiaPrima(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.casa, self.runs, self.origine = base / "casa", base / "casa" / "runs", base / "origine.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.origine), dove=base)
        self.git("init", "-q", "-b", "main", str(self.casa), dove=base)
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false"),
                               ("remote.origin.url", str(self.origine))):
            self.git("config", chiave, valore)
        (self.casa / ".gitignore").write_text("runs/\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "primo")
        self.chiamate, self.richieste, self.rotti = [], [{"number": 7}], ()

    def git(self, *args, dove=None):
        fatto = subprocess.run(["git", *args], cwd=dove or self.casa, capture_output=True, text=True)
        self.assertEqual(fatto.returncode, 0, fatto.stderr)
        return fatto.stdout.strip()

    def sessione(self, nome, testo, quando):
        """Una sessione della casa: cartella di lavoro, ramo con un commit suo (anche su origin), ordine nel registro."""
        lavoro = self.runs / nome / "worktree"
        self.git("worktree", "add", "-q", "-b", f"ai-house/{nome}", str(lavoro))
        (lavoro / f"{nome}.txt").write_text(nome, encoding="utf-8")
        self.git("add", ".", dove=lavoro)
        self.git("commit", "-q", "-m", nome, dove=lavoro)
        self.git("push", "-q", "origin", f"ai-house/{nome}")
        (self.runs / nome / "events.jsonl").write_text(
            json.dumps({"phase": "session_start", "detail": testo}) + "\n", encoding="utf-8")
        os.utime(self.runs / nome / "events.jsonl", (1, 1))  # ferma da tempo: non è viva
        return {"session": nome, "project": "p", "task": testo.split(".")[0], "status": "approvata", "last": quando}

    def esegui(self, comando, **kw):
        self.chiamate.append(comando)
        if comando[0] == "gh":
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.richieste))
        if any(r in comando for r in self.rotti):
            return SimpleNamespace(returncode=1, stdout="")
        return subprocess.run(comando, **kw)

    def pulisci(self, *sommari):
        return giro.giro(self.runs, list(sommari), lambda _n: False, adesso="20261230", applica=True,
                         esegui=self.esegui)["spostate"]

    def due_uguali(self):
        return self.sessione("prima", ORDINE, 1), self.sessione("dopo", ORDINE, 2)

    def su_origin(self):
        return {r.split("\t")[1]: r.split("\t")[0] for r in self.git("ls-remote", "origin").splitlines()}

    def intatta(self, nome="prima"):
        self.assertIn(f"refs/heads/ai-house/{nome}", self.su_origin())
        self.git("rev-parse", "--verify", f"refs/heads/ai-house/{nome}")
        self.assertTrue((self.runs / nome / "worktree" / f"{nome}.txt").is_file())
        self.assertNotIn(["gh", "pr", "close"], [c[:3] for c in self.chiamate])

    def test_due_ordini_diversi_con_la_stessa_prima_frase_restano(self):
        a = self.sessione("prima", ORDINE, 1)
        b = self.sessione("dopo", "Aggiungi un pulsante. Il pulsante è verde e apre il menù.", 2)
        self.assertEqual(self.pulisci(a, b), [])
        self.intatta("prima")
        self.intatta("dopo")

    def test_stesso_ordine_toglie_la_vecchia_e_lascia_la_copia(self):
        sommari = self.due_uguali()
        punta = self.git("rev-parse", "ai-house/prima")
        self.assertEqual(self.pulisci(*sommari), ["prima"])
        origin = self.su_origin()
        self.assertEqual(origin.get("refs/tags/archivio/prima"), punta)
        self.assertNotIn("refs/heads/ai-house/prima", origin)
        self.assertEqual(self.git("branch", "--list", "ai-house/prima"), "")
        self.assertIn("refs/heads/ai-house/dopo", origin)
        self.assertTrue((self.runs / "dopo" / "worktree" / "dopo.txt").is_file())

    def resta_perche_lavora(self, vecchia, nuova):
        for in_main in (True, False):  # «già in main» perché non ha ancora salvato niente, oppure superata dalla nuova
            esito = giro.giro(self.runs, [vecchia, nuova], lambda n: in_main and n == "prima", adesso="20261230",
                              applica=True, esegui=self.esegui)
            self.assertEqual((esito["da_togliere"], esito["spostate"]), ([], []))
            self.assertIn({"session": "prima", "motivo": "sta lavorando"}, esito["restano"])
            self.intatta()

    def test_sessione_accesa_che_tace_da_un_po_resta(self):
        vecchia, nuova = self.due_uguali()
        self.resta_perche_lavora({**vecchia, "status": "ferma?", "pid": os.getpid()}, nuova)

    def test_sessione_accesa_con_un_errore_resta(self):
        vecchia, nuova = self.due_uguali()
        self.resta_perche_lavora({**vecchia, "status": "errore", "pid": os.getpid()}, nuova)

    def test_sessione_che_ha_scritto_da_poco_resta_anche_senza_processo(self):
        vecchia, nuova = self.due_uguali()
        os.utime(self.runs / "prima" / "events.jsonl")
        self.resta_perche_lavora({**vecchia, "status": "errore"}, nuova)

    def test_se_la_copia_non_riesce_non_si_cancella_niente(self):
        sommari = self.due_uguali()
        self.rotti = ("push",)
        self.assertEqual(self.pulisci(*sommari), [])
        self.intatta()

    def test_se_git_non_dice_dov_e_il_ramo_non_si_cancella_niente(self):
        sommari = self.due_uguali()
        for rotto in ("ls-remote", "for-each-ref"):
            self.rotti = (rotto,)
            self.assertEqual(self.pulisci(*sommari), [], rotto)
            self.intatta()

    def test_cartella_con_un_file_non_salvato_resta(self):
        sommari = self.due_uguali()
        (self.runs / "prima" / "worktree" / "appunti.txt").write_text("da salvare", encoding="utf-8")
        self.assertEqual(self.pulisci(*sommari), [])
        self.intatta()
        self.assertTrue((self.runs / "prima" / "worktree" / "appunti.txt").is_file())

    def test_cartella_su_un_commit_che_il_ramo_non_ha_resta(self):
        sommari = self.due_uguali()
        lavoro = self.runs / "prima" / "worktree"
        self.git("checkout", "-q", "--detach", dove=lavoro)
        self.git("commit", "-q", "--allow-empty", "-m", "fuori dal ramo", dove=lavoro)
        self.assertEqual(self.pulisci(*sommari), [])
        self.intatta()

    def test_mai_con_la_forza(self):
        """Un file che nasce fra il controllo e la rimozione: git si rifiuta, e la sessione resta."""
        sommari = self.due_uguali()
        lavoro = self.runs / "prima" / "worktree"
        vero = self.esegui

        def esegui(comando, **kw):
            if comando[:3] == ["git", "worktree", "remove"]:
                (lavoro / "ultimo.txt").write_text("appena nato", encoding="utf-8")
            return vero(comando, **kw)
        self.esegui = esegui
        self.assertEqual(self.pulisci(*sommari), [])
        self.assertTrue((lavoro / "ultimo.txt").is_file())
        self.assertIn("refs/heads/ai-house/prima", self.su_origin())

    def test_ramo_diverso_sul_mac_e_su_origin_due_copie(self):
        sommari = self.due_uguali()
        lavoro = self.runs / "prima" / "worktree"
        su = self.git("rev-parse", "ai-house/prima")
        self.git("commit", "-q", "--allow-empty", "-m", "mai spinto", dove=lavoro)
        qui = self.git("rev-parse", "ai-house/prima")
        self.assertEqual(self.pulisci(*sommari), ["prima"])
        copie = {sha for nome, sha in self.su_origin().items() if nome.startswith("refs/tags/archivio/prima")}
        self.assertEqual(copie, {su, qui})

    def test_se_il_ramo_si_muove_durante_la_pulizia_non_si_cancella(self):
        sommari = self.due_uguali()
        vero = self.esegui

        def esegui(comando, **kw):
            fatto = vero(comando, **kw)
            if comando[:3] == ["git", "worktree", "remove"]:
                albero = self.git("rev-parse", "ai-house/prima^{tree}")
                nuovo = self.git("commit-tree", "-p", "ai-house/prima", "-m", "nuovo", albero)
                self.git("push", "-q", "origin", f"{nuovo}:refs/heads/ai-house/prima")
            return fatto
        self.esegui = esegui
        self.assertEqual(self.pulisci(*sommari), [])
        self.assertIn("refs/heads/ai-house/prima", self.su_origin())
        self.git("rev-parse", "--verify", "refs/heads/ai-house/prima")


if __name__ == "__main__":
    unittest.main()
