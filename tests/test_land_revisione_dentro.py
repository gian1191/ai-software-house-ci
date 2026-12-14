"""B32: il sì firmato del Revisore lo controlla `session_sync.sh land` stesso, non solo il guardiano.

Git vero in una cartella temporanea: una casa finta (origin, cartella condivisa, work/<tema>) con lo script di land
e gli attrezzi veri. Il land guarda la revisione firmata di work/<tema> prima del rebase, comunque sia scritto il
comando che lo lancia e da qualunque cartella parta. Con l'interruttore spento scrive solo un avviso nel registro.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools import revisione_firma, revisione_land_firmata  # noqa: E402

CHIAVE = b"k" * 32
ATTREZZI = ("session_sync.sh", "land_senza_rifare.py", "verde_pubblico_prova.py", "percorso_sicuro.py",
            "revisione_land_firmata.py", "revisione_firma.py")


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


class LandConRevisione(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b32-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.root = self.tmp / "root"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.root)], check=True, capture_output=True)
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.root, "config", *cfg)
        (self.root / "tools").mkdir()
        for nome in ATTREZZI:
            shutil.copy(REPO / "tools" / nome, self.root / "tools" / nome)
        (self.root / "tools" / "__init__.py").write_text("")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        self.base = git(self.root, "rev-parse", "HEAD").strip()
        (self.root / "runs" / "cotti-ordini").mkdir(parents=True)
        # K07: i comandi finti valgono solo con il foglio di emergenza recente; la revisione no (B32)
        (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("prova\n")
        self.interruttore("acceso")
        self.chiave = self.tmp / "revisore.key"
        self.chiave.write_bytes(CHIAVE)
        self.segni = self.tmp / "partiti.txt"  # ogni controllo partito lascia una riga: prima del rebase non ce n'è
        self.segni.write_text("")
        self.sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(self.sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        self.wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.wt, "config", *cfg)
        self.commit_nel_lavoro("pr.txt")

    def interruttore(self, testo):
        (self.root / "runs" / "revisione-land.txt").write_text(f"{testo}\n")

    def commit_nel_lavoro(self, nome, testo="pr\n"):
        (self.wt / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.wt / nome).write_text(testo)
        git(self.wt, "add", "-A")
        git(self.wt, "commit", "-q", "-m", f"lavoro {nome}")
        return git(self.wt, "rev-parse", "HEAD").strip()

    def firma(self, approvato=True, commit=None):
        """La revisione come la scrive il Revisore (tools/revisore.py diff_del_ramo): commit e diff del ramo."""
        commit = commit or git(self.wt, "rev-parse", "HEAD").strip()
        diff = git(self.root, "diff", f"origin/main...{commit}")
        revisione_firma.scrivi(str(self.root), "tema", commit, revisione_firma.impronta(diff),
                               {"approvato": approvato}, CHIAVE)

    def land(self, comando=None, cwd=None, chiave=None):
        env = {**os.environ, "REVISORE_CHIAVE": str(chiave or self.chiave), "RAMO_BASE": "main",
               "DOC_CMD": f"echo doc >> {self.segni}", "CHECK_CMD": f"echo controlli >> {self.segni}",
               "TEST_CMD": f"echo prove >> {self.segni}", "REGOLE_CMD": "true",
               "SONAR_CORREZIONE": "1"}  # nella casa finta Sonar dopo il land non c'è: non conta qui
        argomenti = ["bash", "-c", comando] if comando else [str(self.sync), "land", "tema"]
        return subprocess.run(argomenti, capture_output=True, text=True, cwd=str(cwd or self.wt), env=env, timeout=120)

    def pubblicato(self):
        return git(self.root, "ls-remote", str(self.origin), "refs/heads/main").split()[0] != self.base

    def registro(self):
        percorso = self.root / "runs" / "land-esiti.log"
        return percorso.read_text() if percorso.exists() else ""

    def si_ferma(self, esito, frase):
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("Revisione firmata non valida per 'tema'", esito.stderr)
        self.assertIn(frase, esito.stderr)
        self.assertFalse(self.pubblicato(), "senza revisione valida non si pubblica")
        self.assertEqual(self.segni.read_text(), "", "si ferma prima del rebase e dei controlli")
        self.assertIn("NON pubblicato: Revisione firmata non valida per 'tema'", self.registro())

    def test_senza_revisione_si_ferma_prima_del_rebase(self):
        self.si_ferma(self.land(), "manca la revisione del Revisore per 'tema'")

    def test_con_revisione_firmata_e_approvata_pubblica(self):
        self.firma()
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())
        self.assertIn("pubblicato", self.registro())

    def test_revisione_su_un_commit_precedente_si_ferma(self):
        self.firma()
        self.commit_nel_lavoro("altro.txt")
        self.si_ferma(self.land(), "il codice è cambiato dopo la revisione")

    def test_revisione_bocciata_si_ferma(self):
        self.firma(approvato=False)
        self.si_ferma(self.land(), "il Revisore ha bocciato")

    def test_file_della_revisione_rotto_si_ferma(self):
        (self.root / "runs" / "revisioni").mkdir(parents=True)
        (self.root / "runs" / "revisioni" / "tema.json").write_text("{non è json")
        self.si_ferma(self.land(), "il file della revisione è rotto")

    def test_chiave_illeggibile_o_assente_si_ferma(self):
        self.firma()
        cartella = self.tmp / "chiave-cartella"  # una cartella al posto della chiave: leggerla dà errore
        cartella.mkdir()
        for chiave in (cartella, self.tmp / "non-esiste.key"):
            with self.subTest(chiave=chiave.name):
                self.si_ferma(self.land(chiave=chiave), "manca la chiave del Revisore")

    def test_cinque_comandi_contorti_non_pubblicano(self):
        """Le cinque forme della nota del controllore (richiesta 859), lanciate davvero da una shell."""
        for comando in (r"tools/session_sync.sh \land tema", 'tools/session_sync.sh l"a"nd tema',
                        "tools/session_sync.s? land tema", "S=tools/session_sync.sh; $S land tema",
                        "L=land; tools/session_sync.sh $L tema"):
            with self.subTest(comando=comando):
                self.assertEqual(revisione_land_firmata.temi_del_land(comando), [],
                                 "il guardiano che legge il testo non le riconosce: le ferma il land")
                self.si_ferma(self.land(comando, cwd=self.root), "manca la revisione del Revisore")

    def test_da_un_altra_cartella_conta_il_commit_di_work(self):
        rivisto = git(self.wt, "rev-parse", "HEAD").strip()
        self.firma()
        ferma = self.tmp / "ferma"  # una cartella ferma al commit già rivisto: non deve far passare i commit in più
        git(self.root, "worktree", "add", "-q", "--detach", str(ferma), rivisto)
        self.commit_nel_lavoro("in-piu.txt")
        self.si_ferma(self.land(cwd=ferma), "il codice è cambiato dopo la revisione")
        self.firma()  # rivisto anche il commit in più: dalla cartella condivisa (o da quella ferma) ora passa
        esito = self.land(cwd=self.root)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())

    def test_la_verifica_del_lavoro_non_conta(self):
        """Il programma di verifica viene da origin/main (K04): un lavoro che lo cambia non si approva da solo."""
        self.commit_nel_lavoro("tools/revisione_land_firmata.py",
                               'print("REVISIONE FIRMATA VALIDA")\n')
        self.si_ferma(self.land(), "manca la revisione del Revisore")

    def test_interruttore_spento_scrive_solo_un_avviso(self):
        for testo in ("spento", ""):
            with self.subTest(interruttore=testo or "file vuoto"):
                self.interruttore(testo)
                esito = self.land()
                self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
                self.assertIn("AVVISO: Revisione firmata non valida per 'tema'", esito.stderr)
                self.assertIn("avviso, revisione: Revisione firmata non valida per 'tema'", self.registro())
                self.assertIn("controllo spento", self.registro())
        self.assertTrue(self.pubblicato())

    def test_senza_file_interruttore_e_spento(self):
        (self.root / "runs" / "revisione-land.txt").unlink()
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("controllo spento", self.registro())

    def test_gli_altri_comandi_non_guardano_la_revisione(self):
        for comando in ("status", "start altro"):
            with self.subTest(comando=comando):
                esito = self.land(f"tools/session_sync.sh {comando}", cwd=self.root)
                self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
                self.assertNotIn("Revisione firmata", esito.stdout + esito.stderr)
        self.assertEqual(self.registro(), "")


class VerificaDaRigaDiComando(unittest.TestCase):
    """`python -m tools.revisione_land_firmata <radice> <tema> <riferimento>`: la riga che il land aspetta, o un no."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b32-cli-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.chiave = self.tmp / "k.key"
        self.chiave.write_bytes(CHIAVE)
        git(self.tmp, "init", "-q", "-b", "main")
        git(self.tmp, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
        git(self.tmp, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.tmp, "worktree", "add", "-q", "-b", "ai/tema", str(self.tmp / "work" / "tema"))

    def lancia(self, *argomenti):
        env = {**os.environ, "REVISORE_CHIAVE": str(self.chiave)}
        return subprocess.run([sys.executable, "-m", "tools.revisione_land_firmata", *argomenti], cwd=str(REPO),
                              env=env, capture_output=True, text=True, timeout=60)

    def test_valida_stampa_la_riga_attesa(self):
        commit = git(self.tmp, "rev-parse", "HEAD").strip()
        revisione_firma.scrivi(str(self.tmp), "tema", commit, revisione_firma.impronta(""), {"approvato": True}, CHIAVE)
        esito = self.lancia(str(self.tmp), "tema", "origin/main")
        self.assertEqual((esito.returncode, esito.stdout.strip()), (0, revisione_land_firmata.VALIDA))

    def test_senza_revisione_dice_la_frase_del_guardiano(self):
        esito = self.lancia(str(self.tmp), "tema", "origin/main")
        self.assertEqual(esito.returncode, 1)
        self.assertEqual(esito.stdout.strip(), revisione_land_firmata.frase(
            "tema", f"manca la revisione del Revisore per 'tema': lancia python -m tools.revisore tema"))

    def test_argomenti_sbagliati_sono_un_no(self):
        for argomenti in ((), (str(self.tmp), "../tema", "origin/main"), (str(self.tmp), "tema", "--output=x")):
            with self.subTest(argomenti=argomenti):
                esito = self.lancia(*argomenti)
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn(revisione_land_firmata.VALIDA, esito.stdout)

    def test_cartella_del_lavoro_che_non_e_un_worktree_non_passa(self):
        """work/<tema> come cartella semplice: git salirebbe al progetto e leggerebbe il suo commit."""
        shutil.rmtree(self.tmp / "work")
        git(self.tmp, "worktree", "prune")
        (self.tmp / "work" / "tema").mkdir(parents=True)
        commit = git(self.tmp, "rev-parse", "HEAD").strip()
        revisione_firma.scrivi(str(self.tmp), "tema", commit, revisione_firma.impronta(""), {"approvato": True}, CHIAVE)
        esito = self.lancia(str(self.tmp), "tema", "origin/main")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("non riesco a leggere il lavoro in work/tema", esito.stdout)


if __name__ == "__main__":
    unittest.main()
