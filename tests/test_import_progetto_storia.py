"""Ordini B97, K86 e K92: l'importazione non manda su GitHub una chiave rimasta nei salvataggi vecchi, e lo dice anche
quando non spinge; una chiave che sta solo sul disco non la salva mai lo script.

Git è vero (cartelle temporanee, un remoto «bare» al posto di GitHub), gh è finto.
"""
import json
import os
import re
import shutil
import subprocess
import time
import unittest
from pathlib import Path

from tests import nel_recinto
from tests.test_shell_prove import Ambiente

FRASE = "la chiave è nella storia: cambiala e ripulisci la storia"
AVVISO = "nella storia c'è una chiave: prima di spingere a mano, cambiala e ripulisci la storia"
OPZIONE = "--ho-cambiato-le-chiavi"
CONSIGLIO = r"crea un ramo nuovo da qui \((git checkout -b importazione-[0-9-]+)\) e rilancia"
FIRMA = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t",
         "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


class TestImportConChiaveNellaStoria(unittest.TestCase):
    def setUp(self):
        self.a = Ambiente(self)
        self.script = self.a.copia("scripts/import_project.sh")
        casa = self.script.parent.parent
        (casa / "tools").mkdir()
        (casa / "tools" / "project_config.py").write_text('print("config ok")\n', encoding="utf-8")
        (self.a.home / "Desktop").mkdir()
        self.a.finto("gh", 'case "$1 $2" in "api user") echo io;; esac')
        self.progetto = self.a.dir / "miolavoro"
        self.progetto.mkdir()
        self.git("init", "-q", "-b", "main")
        self.salva("file.txt")

    def git(self, *args, cartella: Path | None = None, input_: str | None = None, env: dict | None = None) -> str:
        if args[0] == "add":
            nel_recinto.salta_con_una_chiave(*args)
        tutto = {**os.environ, "HOME": str(self.a.home), **FIRMA, **(env or {})}
        return subprocess.run(["git", *args], cwd=cartella or self.progetto, env=tutto, input=input_,
                              capture_output=True, text=True, check=True).stdout

    def salva(self, *nomi: str) -> None:
        """Un salvataggio vero che aggiunge questi file (anche se ignorati)."""
        for nome in nomi:
            file = self.progetto / nome
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"contenuto di {nome}\n", encoding="utf-8")
            self.git("add", "-f", "--", nome)
        self.git("commit", "-q", "-m", "salvo")

    def togli(self, nome: str) -> None:
        self.git("rm", "-q", "--", nome)
        self.git("commit", "-q", "-m", "tolgo")

    def remoto(self) -> Path:
        cartella = self.a.dir / "remoto.git"
        self.git("init", "-q", "--bare", str(cartella))
        self.git("remote", "add", "origin", str(cartella))
        return cartella

    def importa(self, *opzioni: str) -> subprocess.CompletedProcess:
        nel_recinto.salta_con_una_chiave(*(file.name for file in self.progetto.rglob("*")))
        # S22c: una provvisoria dove il git e il python3 di Apple possono scrivere xcrun_db nel recinto della casa.
        return self.a.lancia(self.script, *opzioni, str(self.progetto), extra={**FIRMA, "TMPDIR": str(self.a.dir)})

    def lasciati(self, temporanea: Path) -> list[str]:
        """I file rimasti nella cartella. Non conta xcrun_db: nel recinto lo scrive il git di Apple, non lo script."""
        return [file.name for file in temporanea.iterdir() if file.name != "xcrun_db"]

    def fermato(self, esito: subprocess.CompletedProcess, *nomi: str) -> None:
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertIn(FRASE, esito.stderr)
        for nome in nomi:
            self.assertIn(nome, esito.stderr)
        self.assertNotIn("repo create", self.a.registro())

    def parte_con_la_spinta(self, nome: str) -> None:
        """Con l'opzione lo script non dice «resta fuori» di una chiave che sta nel ramo che parte (G74b)."""
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn(f"parte con questa spinta: {nome} (ramo main)\n", esito.stdout)

    def spinto(self, cartella: Path) -> bool:
        return bool(self.git("for-each-ref", cartella=cartella).strip())

    def test_env_nei_salvataggi_vecchi_niente_spinta(self):
        self.salva(".env")
        self.togli(".env")
        remoto = self.remoto()
        self.fermato(self.importa(), ".env")
        self.assertFalse(self.spinto(remoto))

    def test_env_ancora_salvato_niente_repository_nuovo(self):
        self.salva(".env")
        self.fermato(self.importa(), ".env")

    def test_ogni_tipo_di_file_delle_chiavi(self):
        nomi = [".env.locale", "conf/prod.env", "certificati/server.pem", "id.key", "credentials-google.json",
                "cartella con spazi/chiavè.KEY"]
        self.salva(*nomi)
        for nome in nomi:
            self.togli(nome)
        self.fermato(self.importa(), *nomi)

    def test_chiave_su_un_altro_ramo(self):
        self.git("checkout", "-q", "-b", "vecchio")
        self.salva("segreto.pem")
        self.git("checkout", "-q", "main")
        self.fermato(self.importa(), "segreto.pem")

    def test_chiave_entrata_con_un_cambio_di_nome(self):
        self.salva("appunti.txt")
        self.git("mv", "appunti.txt", "server.key")
        self.git("commit", "-q", "-m", "rinomino")
        self.togli("server.key")
        self.fermato(self.importa(), "server.key")
        self.parte_con_la_spinta("server.key")

    def test_chiave_entrata_mentre_si_uniscono_due_rami(self):
        self.git("checkout", "-q", "-b", "altro")
        self.salva("altro.txt")
        self.git("checkout", "-q", "main")
        self.salva("main.txt")
        self.git("merge", "-q", "--no-commit", "--no-ff", "altro")
        self.salva("unione.pem")
        self.togli("unione.pem")
        self.fermato(self.importa(), "unione.pem")
        self.parte_con_la_spinta("unione.pem")

    def test_salvataggio_sostituito_sul_computer_conta_quello_vero(self):
        self.salva(".env")
        vecchio = self.git("rev-parse", "HEAD").strip()
        pulito = self.git("commit-tree", "HEAD~1^{tree}", "-p", "HEAD~1", "-m", "finto").strip()
        self.git("replace", vecchio, pulito)
        self.fermato(self.importa(), ".env")

    def test_salvataggio_nascosto_da_un_graft_conta_quello_vero(self):
        self.salva(".env")
        self.togli(".env")
        primo = self.git("rev-parse", "HEAD~2").strip()
        ultimo = self.git("rev-parse", "HEAD").strip()
        grafts = self.progetto / ".git" / "info" / "grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text(f"{ultimo} {primo}\n", encoding="utf-8")  # il salvataggio con .env sparisce dalla storia
        self.fermato(self.importa(), ".env")
        self.parte_con_la_spinta(".env")

    def test_chiave_nel_primo_salvataggio_anche_con_showroot_spento(self):
        shutil.rmtree(self.progetto / ".git")
        self.git("init", "-q", "-b", "main")
        self.git("config", "log.showRoot", "false")
        self.salva(".env")
        self.togli(".env")
        self.fermato(self.importa(), ".env")

    def test_si_ferma_a_metà_e_non_lascia_file_temporanei(self):
        (self.progetto / ".git" / "refs" / "heads" / "rotto").write_text("deadbeef" * 5 + "\n", encoding="utf-8")
        temporanea = self.a.dir / "temporanea"
        temporanea.mkdir()
        esito = self.a.lancia(self.script, str(self.progetto), extra={**FIRMA, "TMPDIR": str(temporanea)})
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertNotIn("repo create", self.a.registro())
        self.assertEqual(self.lasciati(temporanea), [])

    def test_storia_pulita_spinge_come_oggi(self):
        self.salva(".env.example", "chiavi.md", "credentials.txt")
        remoto = self.remoto()
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertTrue(self.spinto(remoto))
        self.assertNotIn("chiave", esito.stdout + esito.stderr)

    def test_storia_pulita_crea_il_repository(self):
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("repo create miolavoro --private", self.a.registro())

    def test_con_l_opzione_spinge_e_avvisa(self):
        self.salva(".env")
        self.togli(".env")
        remoto = self.remoto()
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertTrue(self.spinto(remoto))
        self.assertIn("ATTENZIONE", esito.stdout)
        self.assertIn(".env", esito.stdout)

    def test_opzione_scritta_in_fondo(self):
        self.salva(".env")
        esito = self.a.lancia(self.script, str(self.progetto), OPZIONE, extra=FIRMA)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("ATTENZIONE", esito.stdout)
        self.assertIn("repo create miolavoro --private", self.a.registro())

    def test_il_messaggio_dice_come_proseguire(self):
        self.salva(".env")
        self.assertIn(OPZIONE, self.importa().stderr)

    def test_senza_github_non_spinge_e_non_si_ferma(self):
        self.salva(".env")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)

    # Ordine K86: il controllo gira sempre, i tag che puntano dritti a un albero o a un file, messaggi precisi,
    # .gitignore che copre le chiavi e nomi nuovi.

    def test_senza_github_avvisa_e_dice_il_ramo(self):
        self.salva(".env")
        self.togli(".env")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn(AVVISO, esito.stdout)
        self.assertIn(".env (ramo main)", esito.stdout)
        self.assertNotIn("repo create", self.a.registro())

    def test_senza_github_storia_pulita_nessun_avviso(self):
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn("chiave", esito.stdout + esito.stderr)

    def test_tag_che_punta_dritto_a_un_albero(self):
        albero = self.albero_con(".env")
        self.git("tag", "albero", albero)
        esito = self.importa()
        self.fermato(esito, ".env (etichetta albero)")

    def test_tag_annotato_che_punta_a_un_albero(self):
        albero = self.albero_con("conf/server.pem")
        self.git("tag", "-a", "-m", "albero", "annotato", albero)
        self.fermato(self.importa(), "conf/server.pem (etichetta annotato)")

    def test_tag_che_punta_dritto_a_un_file_ferma_e_dice_quale(self):
        file = self.git("hash-object", "-w", "--stdin", input_="SEGRETO=1\n").strip()
        self.git("tag", "solofile", file)
        esito = self.importa()
        self.fermato(esito, "etichetta solofile: punta dritta a un file senza nome")

    def test_l_errore_dice_dove_sta_ogni_file(self):
        self.git("checkout", "-q", "-b", "vecchio")
        self.salva("segreto.pem")
        self.git("tag", "v1")
        self.git("checkout", "-q", "main")
        self.salva("doppio.key")
        self.togli("doppio.key")
        self.git("branch", "copia")
        esito = self.importa()
        self.fermato(esito, "file trovato: segreto.pem (ramo vecchio, etichetta v1)",
                     "file trovato: doppio.key (ramo copia, ramo main)")

    def test_chiave_nella_stash_dice_dove(self):
        nel_recinto.salta_con_una_chiave("nascosto.pem")
        (self.progetto / "nascosto.pem").write_text("x\n", encoding="utf-8")
        self.git("stash", "push", "-q", "-u")
        self.fermato(self.importa(), "nascosto.pem (riferimento refs/stash)")

    def test_chiave_nel_salvataggio_attuale_fuori_dai_rami(self):
        self.git("checkout", "-q", "--detach")
        self.salva("staccato.key")
        self.fermato(self.importa(), "staccato.key (salvataggio attuale, fuori dai rami)")

    def test_con_l_opzione_distingue_cosa_parte(self):
        self.salva(".env")
        self.togli(".env")
        self.git("checkout", "-q", "-b", "altro")
        self.salva("altro.pem")
        self.git("checkout", "-q", "main")
        remoto = self.remoto()
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("parte con questa spinta: .env (ramo altro, ramo main)", esito.stdout)
        self.assertIn("resta fuori da questa spinta: altro.pem (ramo altro)", esito.stdout)
        self.assertNotIn("vanno su GitHub", esito.stdout)
        self.assertEqual(self.git("for-each-ref", "--format=%(refname)", cartella=remoto).split(), ["refs/heads/main"])

    def test_chiave_solo_sul_disco_non_viene_salvata_dallo_script(self):
        nomi = ["server.pem", "x.key", "prod.env", "credentials-x.json", ".env.locale", "id_rsa", "id_ed25519",
                "cert.p12", "cert.pfx", ".npmrc", ".netrc", "secrets.json"]
        for nome in [*nomi, ".env.example"]:
            (self.progetto / "sotto" / nome).parent.mkdir(exist_ok=True)
            (self.progetto / "sotto" / nome).write_text("x\n", encoding="utf-8")
        remoto = self.remoto()
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        salvati = self.git("ls-tree", "-r", "--name-only", "HEAD").split("\n")
        for nome in nomi:
            self.assertNotIn(f"sotto/{nome}", salvati, nome)
        self.assertIn("sotto/.env.example", salvati)
        self.assertTrue(self.spinto(remoto))
        self.assertNotIn("l'ho trovata sul disco", esito.stdout)  # le ferma già il .gitignore (K92)

    def nome_nuovo(self, nome: str) -> None:
        self.salva(nome)
        self.togli(nome)
        self.fermato(self.importa(), nome)

    def test_nome_id_rsa(self):
        self.nome_nuovo("ssh/id_rsa")

    def test_nome_id_ed25519(self):
        self.nome_nuovo("id_ed25519")

    def test_nome_p12(self):
        self.nome_nuovo("cert/firma.p12")

    def test_nome_pfx(self):
        self.nome_nuovo("firma.PFX")

    def test_nome_npmrc(self):
        self.nome_nuovo(".npmrc")

    def test_nome_netrc(self):
        self.nome_nuovo("casa/.netrc")

    def test_nome_secrets_json(self):
        self.nome_nuovo("config/secrets.json")

    def test_nomi_simili_non_fermano(self):
        self.salva("id_rsa.pub", "secrets.json.example", "netrc.txt", "npmrc.md")
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn("chiave", esito.stdout + esito.stderr)

    # Ordine K92: una chiave che sta solo sul disco non la salva mai lo script; più veloce; messaggi chiari.

    def remoto_senza(self, remoto: Path, nome: str) -> None:
        """Nel salvataggio dello script e nel remoto il file non c'è; sul disco resta."""
        self.assertNotIn(nome, self.git("ls-tree", "-r", "--name-only", "HEAD").split("\n"))
        self.assertNotIn(nome, self.git("ls-tree", "-r", "--name-only", "main", cartella=remoto).split("\n"))
        self.assertTrue((self.progetto / nome).exists())

    def chiave_riaccesa(self) -> None:
        """Una sottocartella con un suo .gitignore che riaccende le chiavi («!*.key») e una chiave viva dentro."""
        (self.progetto / "sotto").mkdir()
        (self.progetto / "sotto" / ".gitignore").write_text("!*.key\n", encoding="utf-8")
        (self.progetto / "sotto" / "viva.key").write_text("SEGRETO=1\n", encoding="utf-8")

    def chiave_messa_da_parte(self) -> None:
        """Una chiave già messa da parte con «git add» ma mai salvata."""
        (self.progetto / "parte.pem").write_text("SEGRETO=1\n", encoding="utf-8")
        self.git("add", "-f", "--", "parte.pem")

    def non_salvata(self, prepara, nome: str, *opzioni: str) -> None:
        prepara()
        remoto = self.remoto()
        esito = self.importa(*opzioni)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn(f"l'ho trovata sul disco: non la salvo: {nome}", esito.stdout)
        self.assertNotIn(FRASE, esito.stderr)
        self.remoto_senza(remoto, nome)

    def test_chiave_riaccesa_da_una_sottocartella_non_viene_salvata(self):
        self.non_salvata(self.chiave_riaccesa, "sotto/viva.key")

    def test_chiave_riaccesa_da_una_sottocartella_con_l_opzione(self):
        self.non_salvata(self.chiave_riaccesa, "sotto/viva.key", OPZIONE)

    def test_chiave_messa_da_parte_non_viene_salvata(self):
        self.non_salvata(self.chiave_messa_da_parte, "parte.pem")

    def test_chiave_messa_da_parte_con_l_opzione(self):
        self.non_salvata(self.chiave_messa_da_parte, "parte.pem", OPZIONE)

    def test_chiave_messa_da_parte_in_un_progetto_senza_salvataggi(self):
        shutil.rmtree(self.progetto / ".git")
        self.git("init", "-q", "-b", "main")
        (self.progetto / "a*.key").write_text("SEGRETO=1\n", encoding="utf-8")
        (self.progetto / "abc.key").write_text("SEGRETO=1\n", encoding="utf-8")
        self.git("add", "-f", "--", "a*.key")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("l'ho trovata sul disco: non la salvo: a*.key", esito.stdout)
        self.assertNotIn("a*.key", self.git("ls-tree", "-r", "--name-only", "HEAD").split("\n"))

    def test_trecento_etichette_restano_veloci(self):
        testa = self.git("rev-parse", "HEAD").strip()
        self.git("tag", "-a", "-m", "annotata", "annotata")
        annotata = self.git("rev-parse", "annotata").strip()
        righe = [f"create refs/tags/t{n} {testa if n % 2 else annotata}\n" for n in range(300)]
        self.git("update-ref", "--stdin", input_="".join(righe))
        vero = shutil.which("git")
        self.a.finto("git", f'exec "{vero}" "$@"')  # git vero, ma ogni chiamata finisce nel registro
        inizio = time.monotonic()
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertLess(time.monotonic() - inizio, 20)
        chiamate = [riga for riga in self.a.registro().splitlines() if riga.startswith("git ")]
        self.assertEqual(sum(" log " in riga for riga in chiamate), 1, "la storia si legge una volta sola")
        self.assertLess(len(chiamate), 40, "poche chiamate a git, non una per etichetta")

    def test_niente_avviso_sui_grafts(self):
        self.salva(".env")
        self.togli(".env")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn(".env (ramo main)", esito.stdout)
        self.assertNotIn("grafts is deprecated", esito.stdout + esito.stderr)

    def test_tag_di_un_tag_che_punta_a_un_albero(self):
        albero = self.albero_con("dentro/server.pem")
        self.git("tag", "-a", "-m", "primo", "primo", albero)
        self.git("tag", "-a", "-m", "secondo", "secondo", "primo")
        self.git("tag", "-d", "primo")
        self.fermato(self.importa(), "dentro/server.pem (etichetta secondo)")

    def test_chiave_solo_nel_salvataggio_attuale_di_un_altro_worktree(self):
        altro = self.a.dir / "altro-worktree"
        self.git("worktree", "add", "-q", "--detach", str(altro))
        (altro / "w.pem").write_text("SEGRETO=1\n", encoding="utf-8")
        self.git("add", "-f", "--", "w.pem", cartella=altro)
        self.git("commit", "-q", "-m", "chiave", cartella=altro)
        esito = self.importa()
        self.fermato(esito, "file trovato: w.pem (salvataggio attuale del worktree ")
        self.assertNotIn("()", esito.stderr)

    def test_head_staccato_con_l_opzione_dice_che_non_puo_spingere(self):
        self.salva(".env")
        self.togli(".env")
        self.git("checkout", "-q", "--detach")
        remoto = self.remoto()
        esito = self.importa(OPZIONE)
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertIn("non posso spingere: il progetto non è su un ramo", esito.stderr)
        self.assertNotIn("parte con questa spinta", esito.stdout + esito.stderr)
        self.assertFalse(self.spinto(remoto))

    def test_senza_github_un_ramo_rotto_lo_dice(self):
        (self.progetto / ".git" / "refs" / "heads" / "rotto").write_text("deadbeef" * 5 + "\n", encoding="utf-8")
        esito = self.importa("--no-github")
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertIn("un ramo è rotto, non posso controllare la storia", esito.stderr)

    # Ordine G74: le prove che mancavano (note 1, 2 e 3 del giudizio sulla 982) e le frasi nostre nei casi strani.

    def chiave_rinominata(self) -> None:
        """Un file già salvato che sul disco prende un nome da chiave, dove una sottocartella riaccende le chiavi."""
        self.salva("sotto/appunti.txt")
        (self.progetto / "sotto" / ".gitignore").write_text("!*.key\n", encoding="utf-8")
        (self.progetto / "sotto" / "appunti.txt").rename(self.progetto / "sotto" / "viva.key")

    def test_file_salvato_che_prende_un_nome_da_chiave_non_viene_salvato(self):
        self.non_salvata(self.chiave_rinominata, "sotto/viva.key")

    def test_file_salvato_che_prende_un_nome_da_chiave_con_l_opzione(self):
        self.non_salvata(self.chiave_rinominata, "sotto/viva.key", OPZIONE)

    def test_alla_fine_non_resta_nessun_file_provvisorio(self):
        self.salva(".env")
        temporanea = self.a.dir / "temporanea"
        temporanea.mkdir()
        extra = {**FIRMA, "TMPDIR": str(temporanea)}
        for opzioni, codice in ((["--no-github"], 0), ([], 1)):  # arriva in fondo; si ferma per la chiave
            esito = self.a.lancia(self.script, *opzioni, str(self.progetto), extra=extra)
            self.assertEqual(esito.returncode, codice, esito.stderr)
            self.assertIn(".env", esito.stdout + esito.stderr)
            self.assertEqual(self.lasciati(temporanea), [])

    def test_non_posso_spingere_elenca_i_file(self):
        self.salva(".env", "conf/server.pem")
        self.git("checkout", "-q", "--detach")
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn("non posso spingere: il progetto non è su un ramo", esito.stderr)
        for nome in (".env", "conf/server.pem"):
            self.assertIn(f"file trovato: {nome} (ramo main, salvataggio attuale, fuori dai rami)", esito.stderr)

    def non_si_toglie(self, nome: str) -> None:
        """Git non lascia togliere la chiave dal salvataggio: ci si ferma prima di salvare e lo si dice in italiano;
        il comando consigliato funziona davvero."""
        remoto = self.remoto()
        prima = self.git("rev-parse", "HEAD")
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn(f"Errore: non riesco a togliere dal salvataggio questa chiave: {nome}", esito.stderr)
        self.assertIn("Non ho salvato niente e non ho spinto niente su GitHub", esito.stderr)
        self.assertRegex(esito.stderr, r"Il messaggio di git: \S")  # G74b: quello che dice git resta nella frase
        self.assertNotIn("non la salvo", esito.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), prima)
        self.assertFalse(self.spinto(remoto))
        self.assertIn("git rm --cached --sparse -- <file>", esito.stderr)
        self.git("rm", "-q", "--cached", "--sparse", "--", nome)
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn(nome, self.git("ls-tree", "-r", "--name-only", "main", cartella=remoto).split("\n"))

    def test_chiave_segnata_da_saltare_lo_dice_in_italiano(self):
        self.chiave_messa_da_parte()
        self.git("update-index", "--skip-worktree", "parte.pem")
        self.non_si_toglie("parte.pem")

    def test_chiave_fuori_dalla_parte_scaricata_lo_dice_in_italiano(self):
        self.salva("dentro/file.txt")
        (self.progetto / "fuori").mkdir()
        (self.progetto / "fuori" / "x.pem").write_text("SEGRETO=1\n", encoding="utf-8")
        self.git("add", "-f", "--", "fuori/x.pem")
        self.git("sparse-checkout", "set", "dentro")
        self.non_si_toglie("fuori/x.pem")

    def test_head_staccato_senza_chiavi_lo_dice_in_italiano(self):
        self.git("checkout", "-q", "--detach")
        remoto = self.remoto()
        for opzioni in ([OPZIONE], []):
            esito = self.importa(*opzioni)
            self.assertEqual(esito.returncode, 1, esito.stdout)
            self.assertIn("non posso spingere: il progetto non è su un ramo", esito.stderr)
            self.assertRegex(esito.stderr, CONSIGLIO)
            self.assertNotIn("chiav", esito.stderr)
            self.assertNotIn("5/5", esito.stdout)
            self.assertFalse(self.spinto(remoto))

    def test_head_staccato_senza_github_arriva_in_fondo(self):
        self.git("checkout", "-q", "--detach")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("non è tutto a posto. Backup:", esito.stdout)

    def test_git_troppo_vecchio_si_ferma_prima_di_salvare(self):
        prima = self.git("rev-parse", "HEAD")
        vero = shutil.which("git")
        # un git di prima del 2022: «worktree list» non conosce -z e risponde con l'errore d'uso (129)
        self.a.finto("git", f'case " $* " in *" worktree list "*" -z "*) echo "usage: git" >&2; exit 129;; esac\n'
                            f'exec "{vero}" "$@"')
        esito = self.importa()
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn("Errore: questo git è troppo vecchio", esito.stderr)
        self.assertIn("2.36", esito.stderr)
        self.assertNotIn("usage", esito.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), prima)
        self.assertFalse((self.progetto / ".gitignore").exists())
        self.assertNotIn("repo create", self.a.registro())

    def test_consiglia_di_ignorare_la_chiave_non_salvata(self):
        self.chiave_riaccesa()
        self.chiave_messa_da_parte()
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(esito.stdout.count("non la salvo"), 2)
        self.assertEqual(esito.stdout.count("mettila fra i file ignorati (nel .gitignore della sua cartella)"), 1)

    def test_con_tante_etichette_la_riga_resta_corta(self):
        self.salva(".env")
        for n in range(1, 8):
            self.git("tag", f"v{n}")
        self.fermato(self.importa(), "file trovato: .env (ramo main, etichetta v1, etichetta v2, etichetta v3, "
                                     "etichetta v4 e altri 3)\n")

    def test_la_riga_corta_non_nasconde_cosa_parte(self):
        for n in range(1, 8):
            self.git("branch", f"a{n}")
        self.salva("mia.key")
        for n in range(1, 8):
            self.git("branch", "-f", f"a{n}")  # «main» finisce in fondo all'elenco, fra gli «altri»
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("parte con questa spinta: mia.key (ramo a1, ramo a2, ramo a3, ramo a4, ramo a5 e altri 3)\n",
                      esito.stdout)

    # Ordine G74b: un consiglio che non nasconde il lavoro, la storia riletta una volta sola, le ultime prove.

    def segui_il_consiglio(self, *opzioni: str) -> None:
        """Fuori dai rami, con un file nuovo e una modifica: si fa quello che dice lo script e il lavoro resta lì."""
        (self.progetto / "nuovo.txt").write_text("nuovo\n", encoding="utf-8")
        (self.progetto / "file.txt").write_text("modificato\n", encoding="utf-8")
        remoto = self.remoto()
        esito = self.importa(*opzioni)
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertFalse(self.spinto(remoto))
        consiglio = re.search(CONSIGLIO, esito.stderr)
        self.assertIsNotNone(consiglio, esito.stderr)
        self.git(*consiglio.group(1).split()[1:])
        for nome, testo in (("nuovo.txt", "nuovo\n"), ("file.txt", "modificato\n")):
            self.assertEqual((self.progetto / nome).read_text(encoding="utf-8"), testo)
        esito = self.importa(*opzioni)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        ramo = consiglio.group(1).split()[-1]
        self.assertEqual(self.git("show", f"{ramo}:nuovo.txt", cartella=remoto), "nuovo\n")
        self.assertEqual(self.git("show", f"{ramo}:file.txt", cartella=remoto), "modificato\n")

    def test_il_consiglio_non_nasconde_il_lavoro(self):
        self.git("checkout", "-q", "--detach")
        self.segui_il_consiglio()

    def test_il_consiglio_non_nasconde_il_lavoro_con_una_chiave_nella_storia(self):
        self.salva(".env")
        self.togli(".env")
        self.git("checkout", "-q", "--detach")
        self.segui_il_consiglio(OPZIONE)

    def test_il_consiglio_vale_anche_a_meta_di_un_riordino_della_storia(self):
        self.salva("due.txt")
        self.salva("tre.txt")
        self.git("rebase", "-q", "-i", "HEAD~2", env={"GIT_SEQUENCE_EDITOR": "sed -i.bak -e 1s/pick/edit/"})
        self.segui_il_consiglio()

    def test_mille_etichette_con_una_chiave_restano_veloci(self):
        self.salva(".env")
        self.togli(".env")
        testa = self.git("rev-parse", "HEAD").strip()
        self.git("update-ref", "--stdin", input_="".join(f"create refs/tags/t{n} {testa}\n" for n in range(1000)))
        vero = shutil.which("git")
        self.a.finto("git", f'exec "{vero}" "$@"')  # git vero, ma ogni chiamata finisce nel registro
        inizio = time.monotonic()
        esito = self.importa()
        self.assertLess(time.monotonic() - inizio, 20)
        self.fermato(esito, "file trovato: .env (ramo main, etichetta t0, etichetta t1, etichetta t10, "
                            "etichetta t100 e altri 996)\n")
        chiamate = [riga for riga in self.a.registro().splitlines() if riga.startswith("git ")]
        self.assertEqual(sum(" log " in riga for riga in chiamate), 2, "una lettura per trovarla, una per dire dove")
        self.assertLess(len(chiamate), 40, "poche chiamate a git, non una per etichetta")

    def test_dice_i_posti_giusti_con_rami_uniti_alberi_e_nomi_strani(self):
        self.git("tag", "prima")  # qui non c'è ancora nessuna chiave
        self.git("tag", "albero", self.albero_con("a.pem"))
        (self.a.dir / "indice-finto").unlink()
        self.git("tag", "albero2", self.albero_con("\nacapo.key"))
        self.git("checkout", "-q", "-b", "uno")
        self.salva("a.pem")
        self.git("checkout", "-q", "-b", "due", "main")
        self.salva("strano\nnome.key")
        self.git("checkout", "-q", "-b", "unito", "main")
        self.salva("altro.txt")
        self.git("merge", "-q", "-m", "unisco", "uno", "due")
        self.git("tag", "-a", "-m", "finale", "zfinale")
        self.git("checkout", "-q", "main")
        self.fermato(self.importa(),
                     "file trovato: a.pem (ramo unito, ramo uno, etichetta albero, etichetta zfinale)\n",
                     "file trovato: strano\nnome.key (ramo due, ramo unito, etichetta zfinale)\n",
                     "file trovato: \nacapo.key (etichetta albero2)\n")

    def test_chiave_mai_messa_da_parte_fuori_dalla_parte_scaricata_lo_dice_in_italiano(self):
        self.salva("dentro/file.txt", "fuori/file.txt", "fuori/.gitignore")
        (self.progetto / "fuori" / ".gitignore").write_text("!*.pem\n", encoding="utf-8")
        self.git("commit", "-q", "-a", "-m", "riaccendo le chiavi")
        self.git("sparse-checkout", "set", "dentro")
        (self.progetto / "fuori").mkdir(exist_ok=True)
        chiave = self.progetto / "fuori" / "x.pem"
        chiave.write_text("SEGRETO=1\n", encoding="utf-8")
        (self.progetto / "fuori" / ".gitignore").write_text("!*.pem\n", encoding="utf-8")
        remoto = self.remoto()
        prima = self.git("rev-parse", "HEAD")
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn("Errore: non riesco a preparare il salvataggio", esito.stderr)
        self.assertIn("Non ho salvato niente e non ho spinto niente su GitHub", esito.stderr)
        self.assertRegex(esito.stderr, r"Il messaggio di git: \S[^$]*fuori/x\.pem")
        self.assertNotIn("--sparse", esito.stderr)  # git consiglierebbe di aggiungere la chiave per forza
        self.assertNotIn("SEGRETO", esito.stdout + esito.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), prima)
        self.assertFalse(self.spinto(remoto))
        self.assertIn("sposta quel file fuori dalla cartella del progetto, poi rilancia", esito.stderr)
        chiave.rename(self.a.dir / "x.pem")
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn("fuori/x.pem", self.git("ls-tree", "-r", "--name-only", "main", cartella=remoto).split("\n"))

    def git_si_rifiuta_per_altro(self, messaggio: str) -> None:
        """Git si rifiuta, ma non per la parte scaricata: spostare un file già salvato lo toglierebbe anche da GitHub."""
        remoto = self.remoto()
        prima = self.git("rev-parse", "HEAD")
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn("Errore: non riesco a preparare il salvataggio", esito.stderr)
        self.assertIn("Non spostare e non cancellare file", esito.stderr)
        self.assertNotIn("sposta quel file", esito.stderr)
        self.assertRegex(esito.stderr, rf"Il messaggio di git: [^$]*{messaggio}")
        self.assertEqual(self.git("rev-parse", "HEAD"), prima)
        self.assertFalse(self.spinto(remoto))

    def test_un_file_salvato_che_git_non_sa_leggere_non_si_fa_spostare(self):
        # il nome contiene «sparse-checkout» apposta: conta la frase di git, non una parola nel nome del file
        self.salva("sparse-checkout.disegno")
        self.git("config", "filter.grandi.clean", "false")  # come git-lfs quando sul computer manca
        self.git("config", "filter.grandi.required", "true")
        (self.progetto / ".gitattributes").write_text("*.disegno filter=grandi\n", encoding="utf-8")
        (self.progetto / "sparse-checkout.disegno").write_text("modificato\n", encoding="utf-8")
        self.git_si_rifiuta_per_altro(r"sparse-checkout\.disegno")

    def test_il_lucchetto_di_un_altro_git_non_fa_spostare_file(self):
        (self.progetto / ".git" / "index.lock").write_text("", encoding="utf-8")
        self.git_si_rifiuta_per_altro(r"index\.lock")

    def test_gli_avvisi_di_git_si_vedono_come_prima(self):
        self.git("init", "-q", "dentro")
        self.git("commit", "-q", "--allow-empty", "-m", "vuoto", cartella=self.progetto / "dentro")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("embedded git repository: dentro", esito.stderr)

    def test_senza_chiavi_nessun_consiglio(self):
        (self.progetto / "nuovo.txt").write_text("x\n", encoding="utf-8")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn("Consiglio", esito.stdout + esito.stderr)

    def test_con_cinque_posti_esatti_nessun_altri(self):
        self.salva(".env")
        for n in range(1, 5):
            self.git("tag", f"v{n}")
        self.fermato(self.importa(), "file trovato: .env (ramo main, etichetta v1, etichetta v2, etichetta v3, "
                                     "etichetta v4)\n")

    def albero_con(self, nome: str) -> str:
        """Un albero (una fotografia di cartella) con dentro `nome`, senza nessun salvataggio che lo usi."""
        file = self.git("hash-object", "-w", "--stdin", input_="SEGRETO=1\n").strip()
        indice = {"GIT_INDEX_FILE": str(self.a.dir / "indice-finto")}
        self.git("update-index", "--add", "--cacheinfo", f"100644,{file},{nome}", env=indice)
        return self.git("write-tree", env=indice).strip()

    # Ordine G74c: «Fatto» da solo solo quando è arrivato tutto.

    def concluso_con_avviso(self, *opzioni: str) -> subprocess.CompletedProcess:
        esito = self.importa(*opzioni)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertNotIn("Fatto. Backup:", esito.stdout)
        self.assertIn("Finito, ma leggi qui sotto", esito.stdout)
        self.assertNotIn("SEGRETO", esito.stdout + esito.stderr)
        return esito

    def modifica_fuori(self, *nomi: str) -> None:
        for nome in nomi:
            (self.progetto / nome).parent.mkdir(exist_ok=True)
            (self.progetto / nome).write_text("SEGRETO=2\n", encoding="utf-8")

    def test_modifica_fuori_dalla_parte_scaricata_viene_detta(self):
        self.salva("dentro/a.txt", "fuori/b c.txt", "fuori/.npmrc", "fuori/uguale.txt")
        self.git("sparse-checkout", "set", "dentro")
        self.modifica_fuori("fuori/b c.txt", "fuori/.npmrc")
        (self.progetto / "fuori" / "uguale.txt").write_text("contenuto di fuori/uguale.txt\n", encoding="utf-8")
        remoto = self.remoto()
        uscita = self.concluso_con_avviso(OPZIONE).stdout  # .npmrc è già nella storia
        self.assertIn("NON sono nel salvataggio", uscita)
        self.assertIn("   fuori/b c.txt\n", uscita)
        self.assertIn("   fuori/.npmrc (di solito contiene chiavi: non salvarlo)\n", uscita)
        self.assertNotIn("uguale.txt", uscita)
        self.assertIn("git commit e git push.", uscita)
        # il comando consigliato funziona davvero
        self.git("update-index", "--no-skip-worktree", "--", "fuori/b c.txt")
        self.git("add", "--sparse", "--", "fuori/b c.txt")
        self.assertIn("fuori/b c.txt", self.git("diff", "--cached", "--name-only"))
        self.assertEqual(self.git("show", "main:fuori/b c.txt", cartella=remoto), "contenuto di fuori/b c.txt\n")

    def test_modifica_a_un_file_segnato_da_saltare_viene_detta(self):
        self.git("update-index", "--skip-worktree", "file.txt")
        self.modifica_fuori("file.txt")
        uscita = self.concluso_con_avviso("--no-github").stdout
        self.assertIn("   file.txt\n", uscita)
        self.assertNotIn("git push", uscita)
        self.git("update-index", "--no-skip-worktree", "--", "file.txt")
        self.git("add", "--sparse", "--", "file.txt")
        self.assertIn("file.txt", self.git("diff", "--cached", "--name-only"))

    def test_parte_non_scaricata_senza_modifiche_scrive_fatto(self):
        self.salva("dentro/a.txt", "fuori/b.txt")
        self.git("sparse-checkout", "set", "dentro")
        esito = self.importa("--no-github")
        self.assertIn("Fatto. Backup:", esito.stdout, esito.stderr)

    def test_se_non_riesce_a_controllare_lo_dice(self):
        self.git("update-index", "--skip-worktree", "file.txt")
        vero = shutil.which("git")
        self.a.finto("git", f'case " $* " in *" --no-skip-worktree "*) exit 1;; esac\nexec "{vero}" "$@"')
        self.assertIn("Non sono riuscito a controllare", self.concluso_con_avviso("--no-github").stdout)

    def foglio(self, ramo_base) -> Path:
        file = self.progetto / "house-config.json"
        file.write_text(json.dumps({"github": {"base_branch": ramo_base}}), encoding="utf-8")
        return file

    def test_github_nuovo_con_il_solo_ramo_di_lavoro_lo_dice(self):
        self.git("checkout", "-q", "-b", "importazione-1")
        uscita = self.concluso_con_avviso().stdout
        self.assertIn("arrivato solo il ramo di lavoro importazione-1. Il ramo principale main", uscita)
        self.assertIn("git push origin main\n", uscita)
        self.assertNotIn("Prima guarda l'elenco", uscita)

    def test_un_foglio_gia_presente_non_si_tocca(self):
        self.git("branch", "-m", "master")
        self.git("checkout", "-q", "-b", "lavoro")
        file = self.foglio(None)
        prima = file.read_text(encoding="utf-8")
        self.assertIn("git push origin master\n", self.concluso_con_avviso().stdout)
        self.assertEqual(file.read_text(encoding="utf-8"), prima)

    def test_i_file_python_del_progetto_non_partono(self):
        self.git("checkout", "-q", "-b", "lavoro")
        self.foglio(None)
        (self.progetto / "json.py").write_text('open("partito", "w").close()\n', encoding="utf-8")
        self.concluso_con_avviso()
        self.assertFalse((self.progetto / "partito").exists())

    def test_fuori_dai_rami_il_foglio_nasce_dopo_con_il_ramo_giusto(self):
        # il generatore finto fa come quello vero: un foglio già presente resta, il ramo base è quello attuale
        (self.script.parent.parent / "tools" / "project_config.py").write_text(
            "import pathlib, subprocess, sys\n"
            "if '--controlla' in sys.argv or '--metti-da-parte' in sys.argv:\n"  # i due giri su git non fanno il foglio
            "    sys.exit()\n"
            "foglio = pathlib.Path(sys.argv[1]) / 'house-config.json'\n"
            "if not foglio.exists():\n"
            "    ramo = subprocess.run(['git', '-C', sys.argv[1], 'branch', '--show-current'],\n"
            "                          capture_output=True, text=True).stdout.strip()\n"
            "    foglio.write_text(ramo)\n", encoding="utf-8")
        self.git("checkout", "-q", "--detach")
        esito = self.importa()
        self.assertEqual(esito.returncode, 1, esito.stdout)
        foglio = self.progetto / "house-config.json"
        self.assertFalse(foglio.exists())
        consiglio = re.search(CONSIGLIO, esito.stderr)
        self.git(*consiglio.group(1).split()[1:])
        self.concluso_con_avviso()
        self.assertEqual(foglio.read_text(encoding="utf-8"), consiglio.group(1).split()[-1])

    def test_con_chiavi_nella_storia_non_consiglia_di_spingere_alla_cieca(self):
        self.salva(".env")
        self.git("checkout", "-q", "-b", "lavoro")
        esito = self.concluso_con_avviso(OPZIONE)  # nessun messaggio di errore
        self.assertIn("Prima guarda l'elenco qui sopra", esito.stdout)
        self.assertEqual(nel_recinto.senza_appunto_di_apple(esito.stderr), "")

    def test_con_origin_gia_presente_resta_fatto(self):
        self.git("checkout", "-q", "-b", "lavoro")
        self.remoto()
        file = self.foglio(None)
        self.assertIn("Fatto. Backup:", self.importa().stdout)
        self.assertIsNone(json.loads(file.read_text())["github"]["base_branch"])

    def test_senza_github_fuori_dai_rami_consiglia_un_ramo(self):
        self.git("checkout", "-q", "--detach")
        uscita = self.concluso_con_avviso("--no-github").stdout
        self.assertRegex(uscita, r"crea un ramo nuovo da qui \(git checkout -b importazione-[0-9-]+\)")


if __name__ == "__main__":
    unittest.main()
