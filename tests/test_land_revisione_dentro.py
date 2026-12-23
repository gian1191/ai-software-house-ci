"""B32: il sì firmato del Revisore lo controlla `session_sync.sh land` stesso, non solo il guardiano.

Git vero in una cartella temporanea: una casa finta (origin, cartella condivisa, work/<tema>) con lo script di land
e gli attrezzi veri. Il land guarda la revisione firmata di work/<tema> prima del rebase, comunque sia scritto il
comando che lo lancia e da qualunque cartella parta. Con l'interruttore spento scrive solo un avviso nel registro.

K95: la chiave è sempre quella della casa (nella cartella di casa dell'utente): la variabile REVISORE_CHIAVE di chi
lancia il comando non conta. Subito prima del push il land rifà la verifica sul commit che sta per pubblicare, e
l'interruttore si legge senza badare a maiuscole e spazi.

G58: la cartella di casa dove sta la chiave la dice il sistema (l'utente vero), non la variabile HOME di chi lancia il
comando. Per questo le prove danno alla casa finta il suo «Python della casa» (.venv/bin/python): risponde alla sola
domanda «qual è la cartella di casa vera?» con una cartella finta (scritta in casa-vera.txt) e passa ogni altro
comando al Python vero, così com'è.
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
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)
from tests.nel_recinto import serve_fuori_dal_recinto  # noqa: E402

CHIAVE = b"k" * 32
FALSA = b"f" * 32  # una chiave portata da fuori, non quella della casa
ATTREZZI = ("session_sync.sh", "land_senza_rifare.py", "verde_pubblico_prova.py", "percorso_sicuro.py",
            "revisione_land_firmata.py", "revisione_firma.py")


# Il Python finto della casa (G58). Alla domanda sulla cartella di casa vera risponde con casa-vera.txt; se c'è
# durante.sh lo lancia una volta, subito dopo la prima verifica della revisione (nota 2 del giudizio della 966).
PYTHON_FINTO = """#!/bin/sh
if [ "$1" = "-I" ] && [ "$2" = "-c" ]; then
  case "$3" in *getpwuid*) cat "{tmp}/casa-vera.txt"; exit $? ;; esac
fi
if [ "$3" = "tools.revisione_land_firmata" ] && [ -f "{tmp}/durante.sh" ] && [ ! -f "{tmp}/durante.fatto" ]; then
  uscita="$("{python}" "$@")"; codice=$?
  : > "{tmp}/durante.fatto"; sh "{tmp}/durante.sh"
  printf '%s\\n' "$uscita"; exit $codice
fi
exec "{python}" "$@"
"""


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


@serve_fuori_dal_recinto("chiavi")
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
        python = self.root / ".venv" / "bin" / "python"  # G58: il Python della casa, con la casa vera finta
        python.parent.mkdir(parents=True)
        python.write_text(PYTHON_FINTO.format(tmp=self.tmp, python=sys.executable))
        python.chmod(0o755)
        self.casa = self.tmp / "casa"  # la cartella di casa vera (per il sistema): la chiave del Revisore sta lì
        self.casa_vera(self.casa)
        self.chiave = self.casa / revisione_firma.CHIAVE_PREDEFINITA.removeprefix("~/")
        self.chiave.parent.mkdir(parents=True)
        self.chiave.write_bytes(CHIAVE)
        self.fuori = self.tmp / "fuori"  # la cartella di casa (HOME) di chi lancia il comando: per il land non conta
        self.fuori.mkdir()
        self.segni = self.tmp / "partiti.txt"  # ogni controllo partito lascia una riga: prima del rebase non ce n'è
        self.segni.write_text("")
        self.sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(self.sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        self.wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.wt, "config", *cfg)
        self.commit_nel_lavoro("pr.txt")

    def casa_vera(self, cartella):
        """La cartella di casa dell'utente vero, come la dice il sistema (qui: il Python finto della casa)."""
        (self.tmp / "casa-vera.txt").write_text(f"{cartella}\n" if cartella else "")

    def interruttore(self, testo):
        (self.root / "runs" / "revisione-land.txt").write_text(f"{testo}\n")

    def commit_nel_lavoro(self, nome, testo="pr\n"):
        (self.wt / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.wt / nome).write_text(testo)
        git(self.wt, "add", "-A")
        git(self.wt, "commit", "-q", "-m", f"lavoro {nome}")
        return git(self.wt, "rev-parse", "HEAD").strip()

    def firma(self, approvato=True, commit=None, chiave=CHIAVE):
        """La revisione come la scrive il Revisore (tools/revisore.py diff_del_ramo): commit e diff del ramo."""
        commit = commit or git(self.wt, "rev-parse", "HEAD").strip()
        diff = git(self.root, "diff", f"origin/main...{commit}")
        revisione_firma.scrivi(str(self.root), "tema", commit, revisione_firma.impronta(diff),
                               {"approvato": approvato}, chiave)

    def land(self, comando=None, cwd=None, casa=None, **altre):
        """Il land della casa finta; `altre` aggiunge variabili all'ambiente di chi lo lancia (anche REVISORE_CHIAVE)."""
        env = {k: v for k, v in senza_claude().items() if k != "REVISORE_CHIAVE"}
        env.update({"HOME": str(casa or self.fuori), "RAMO_BASE": "main",
                    "DOC_CMD": f"echo doc >> {self.segni}", "CHECK_CMD": f"echo controlli >> {self.segni}",
                    "TEST_CMD": f"echo prove >> {self.segni}", "REGOLE_CMD": "true",
                    "SONAR_CORREZIONE": "1"})  # nella casa finta Sonar dopo il land non c'è: non conta qui
        env.update(altre)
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
        illeggibile = self.tmp / "casa-illeggibile"  # una cartella al posto della chiave: leggerla dà errore
        (illeggibile / revisione_firma.CHIAVE_PREDEFINITA.removeprefix("~/")).mkdir(parents=True)
        for casa in (illeggibile, self.tmp / "casa-senza-chiave"):
            with self.subTest(casa=casa.name):
                self.casa_vera(casa)
                self.si_ferma(self.land(casa=self.casa), "manca la chiave del Revisore")

    def test_casa_portata_da_fuori_con_chiave_falsa_si_ferma(self):
        """G58: HOME verso una cartella con una chiave falsa, foglio firmato con quella: vale la chiave della casa vera."""
        falsa = self.fuori / revisione_firma.CHIAVE_PREDEFINITA.removeprefix("~/")
        falsa.parent.mkdir(parents=True)
        falsa.write_bytes(FALSA)
        self.firma(chiave=FALSA)
        self.si_ferma(self.land(), "la firma non coincide")
        self.si_ferma(self.land("tools/session_sync.s? land tema", cwd=self.root), "la firma non coincide")

    def test_con_la_chiave_vera_passa_da_qualunque_casa(self):
        """G58: chi lancia il comando ha un'altra HOME (anche senza chiave): la firma vera della casa passa lo stesso."""
        self.firma()
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())
        self.assertNotIn("Revisione firmata non valida", esito.stderr)

    def test_casa_vera_che_non_si_legge_si_ferma(self):
        """G58: se il sistema non dice una cartella di casa vera (vuota o non assoluta), nel dubbio è un no."""
        self.firma()
        for cartella in ("", "casa-relativa"):
            with self.subTest(casa_vera=cartella or "vuota"):
                self.casa_vera(cartella)
                self.si_ferma(self.land(casa=self.casa), "non riesco a verificarla")

    def test_chiave_portata_da_fuori_non_conta(self):
        """K95 (nota 1): foglio firmato con una chiave falsa e REVISORE_CHIAVE puntata su quella: non si pubblica."""
        falsa = self.tmp / "falsa.key"
        falsa.write_bytes(FALSA)
        self.firma(chiave=FALSA)
        self.si_ferma(self.land(REVISORE_CHIAVE=str(falsa)), "la firma non coincide")
        self.si_ferma(self.land("tools/session_sync.s? land tema", cwd=self.root, REVISORE_CHIAVE=str(falsa)),
                      "la firma non coincide")

    def test_la_variabile_non_toglie_la_chiave_della_casa(self):
        """REVISORE_CHIAVE verso un file che non c'è: vale lo stesso la chiave della casa, e la firma vera passa."""
        self.firma()
        esito = self.land(REVISORE_CHIAVE=str(self.tmp / "non-esiste.key"))
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())

    def si_ferma_prima_del_push(self, esito, frase):
        """Fermato dalla verifica rifatta subito prima del push: i controlli sono partiti, ma niente è pubblicato."""
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn(f"Revisione firmata non valida per 'tema': {frase}", esito.stderr)
        self.assertFalse(self.pubblicato(), "il commit da pubblicare non è quello rivisto")
        self.assertIn("controlli", self.segni.read_text())
        self.assertIn("NON pubblicato: Revisione firmata non valida per 'tema'", self.registro())

    def test_commit_aggiunto_durante_le_prove_non_si_pubblica(self):
        """K95 (nota 3): un commit entrato in work/<tema> mentre girano i controlli non passa con la firma di prima."""
        self.firma()
        aggiungi = (f"echo controlli >> {self.segni} && echo dopo > {self.wt}/dopo.txt && git -C {self.wt} add -A "
                    f"&& git -C {self.wt} -c user.name=t -c user.email=t@t commit -q -m dopo")
        self.si_ferma_prima_del_push(self.land(CHECK_CMD=aggiungi), "il codice è cambiato dopo la revisione")

    def test_commit_aggiunto_dopo_il_rebase_non_si_pubblica(self):
        """Come sopra, ma con il ramo base mosso: il commit firmato è già stato rimesso in cima con il rebase."""
        self.firma()
        self.sposta_la_base()
        aggiungi = (f"echo controlli >> {self.segni} && echo dopo > {self.wt}/dopo.txt && git -C {self.wt} add -A "
                    f"&& git -C {self.wt} -c user.name=t -c user.email=t@t commit -q -m dopo")
        self.si_ferma_prima_del_push(self.land(CHECK_CMD=aggiungi), "il codice è cambiato dopo la revisione")

    def test_commit_aggiunto_durante_la_prima_verifica_non_si_pubblica(self):
        """Nota 2 (giudizio della 966): il commit di partenza si legge PRIMA della verifica. Un commit entrato mentre
        la prima verifica gira, con la base mossa, non passa: il land si ferma prima del rebase."""
        self.firma()
        self.sposta_la_base()
        (self.tmp / "durante.sh").write_text(
            f"echo dopo > {self.wt}/dopo.txt && git -C {self.wt} add -A "
            f"&& git -C {self.wt} -c user.name=t -c user.email=t@t commit -q -m dopo\n")
        self.si_ferma(self.land(), "il codice è cambiato dopo la revisione")
        self.assertTrue((self.tmp / "durante.fatto").exists(), "il commit è entrato durante la prima verifica")

    def sposta_la_base(self):
        """Un altro lavoro entra in main dopo la revisione: il rebase del land cambierà il commit."""
        altro = self.tmp / "altro"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(altro)], check=True, capture_output=True)
        (altro / "altro.txt").write_text("altro\n")
        git(altro, "add", "-A")
        git(altro, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "altro lavoro")
        git(altro, "push", "-q", "origin", "HEAD:main")
        self.base = git(altro, "rev-parse", "HEAD").strip()  # «pubblicato» vuol dire: main va oltre questo

    def test_revisione_tolta_durante_le_prove_non_si_pubblica(self):
        """K95 (nota 3): subito prima del push la verifica si rifà davvero, non si fida di quella di minuti prima."""
        self.firma()
        foglio = self.root / revisione_firma.CARTELLA / "tema.json"
        self.si_ferma_prima_del_push(self.land(CHECK_CMD=f"echo controlli >> {self.segni} && rm {foglio}"),
                                     "manca la revisione del Revisore")

    def test_ramo_base_mosso_prima_del_land_pubblica_lo_stesso(self):
        """Dopo il rebase il commit cambia, ma è il lavoro rivisto rimesso in cima: la casa continua a pubblicare."""
        self.firma()
        self.sposta_la_base()
        rivisto = git(self.wt, "rev-parse", "HEAD").strip()
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())
        self.assertNotEqual(git(self.wt, "rev-parse", "HEAD").strip(), rivisto, "il rebase ha cambiato il commit")
        self.assertNotIn("Revisione firmata non valida", esito.stderr)

    def test_interruttore_senza_badare_a_maiuscole_e_spazi(self):
        """K95 (nota 4): «Acceso», «ACCESO» e « acceso » valgono acceso."""
        for testo in ("Acceso", "ACCESO", "  acceso  \n"):
            with self.subTest(interruttore=testo):
                self.interruttore(testo)
                self.si_ferma(self.land(), "manca la revisione del Revisore per 'tema'")

    def test_interruttore_con_parola_sconosciuta_vale_spento_e_lo_dice(self):
        self.interruttore("Accesissimo")
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())
        self.assertIn("interruttore con una parola che non conosco: accesissimo, lo considero spento", self.registro())
        self.assertIn("controllo spento", self.registro())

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
                self.assertNotIn("parola che non conosco", self.registro())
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
        self.chiave = self.tmp / "chiave-finta"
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
