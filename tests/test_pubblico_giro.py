"""Il portiere della copia pubblica (tools/pubblico_giro.py) con un archivio git finto e una copia pubblica finta.

Nessuna rete: la copia pubblica è un archivio git in una cartella, GitHub (gh) è finto.
I valori finti sono composti a pezzi: questo file va anche nella copia pubblica.
"""
import contextlib
import fcntl
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pubblico_giro as giro

CHIAVE = "gh" + "p_" + "B" * 36
IDENTITA = {"GIT_AUTHOR_NAME": "prova", "GIT_AUTHOR_EMAIL": "prova" + "@" + "example.com",
            "GIT_COMMITTER_NAME": "prova", "GIT_COMMITTER_EMAIL": "prova" + "@" + "example.com"}
CASA_MAC = "/Us" + "ers/mario"
CASA_LINUX = "/ho" + "me/mario"
PAROLE_FINTE = "Parolafinta\tUtente\nretefinta\trete-di-prova\n"  # il portiere ne vuole almeno due, come quelle vere


def git(cartella, *argomenti):
    return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *argomenti],
                          cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()


class GitHubFinto:
    """Risponde ai comandi gh come farebbe GitHub, senza rete."""

    def __init__(self):
        self.giri, self.pr, self.lavori, self.note, self.comandi = [], [], [], [], []
        self.giri_di = {}  # evento → giri: come GitHub, «--event pull_request» dà solo i giri di quell'evento
        self.git = []  # i comandi che non sono gh (clone, push, fetch…): per vedere che cosa è partito davvero
        self.vero = giro.esegui

    def __call__(self, comando, cwd=None, env=None):
        if comando[0] != "gh":
            self.git.append(comando)
            return self.vero(comando, cwd=cwd, env=env)
        self.comandi.append(comando)
        if comando[1:3] == ["run", "list"]:
            evento = comando[comando.index("--event") + 1] if "--event" in comando else None
            return json.dumps(self.giri_di.get(evento, self.giri))
        if comando[1:3] == ["pr", "list"]:
            return json.dumps(self.pr)
        if comando[1:3] == ["pr", "create"]:
            self.pr.append({"number": 5})
            return ""
        if comando[1] == "api" and comando[2].endswith("/jobs"):
            return json.dumps({"jobs": self.lavori})
        if comando[1] == "api" and comando[2].endswith("/annotations"):
            return json.dumps(self.note)
        return ""


class Banco(unittest.TestCase):
    """Repo privato con il suo origin, copia pubblica, cartella del portiere: tutto in una cartella temporanea."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)], check=False)
        self.casa, self.privato = self.tmp / "casa", self.tmp / "privato"
        self.casa.mkdir()
        (self.casa / "parole-private.txt").write_text(PAROLE_FINTE, encoding="utf-8")
        for nome in ("origine.git", "copia.git"):
            git(self.tmp, "init", "-q", "--bare", nome)
        seme = self.tmp / "seme"
        git(self.tmp, "init", "-q", str(seme))
        (seme / "LEGGIMI.md").write_text("copia\n", encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, IDENTITA)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        git(seme, "add", "-A")
        git(seme, "commit", "-q", "-m", "inizio")
        git(seme, "push", "-q", str(self.tmp / "copia.git"), "HEAD:main")
        git(self.tmp, "clone", "-q", str(self.tmp / "origine.git"), str(self.privato))
        self.scrivi_e_invia({"a.py": "print('ciao')\n"})
        self.gh = GitHubFinto()
        for nome, valore in (("CASA", str(self.casa)), ("PRIVATO", str(self.privato)),
                             ("URL", "file://" + str(self.tmp / "copia.git")), ("PROVA", False), ("esegui", self.gh)):
            patcher = mock.patch.object(giro, nome, valore)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(giro.scanner, "valori_del_mac", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)

    def scrivi_e_invia(self, file, ramo="main"):
        for nome, testo in file.items():
            (self.privato / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.privato / nome).write_text(testo, encoding="utf-8")
        git(self.privato, "add", "-A")
        git(self.privato, "commit", "-q", "-m", "lavoro")
        git(self.privato, "push", "-q", "origin", f"HEAD:{ramo}")
        return git(self.privato, "rev-parse", "HEAD^{tree}")

    def copia(self, ramo="main"):
        return subprocess.run(["git", "-C", str(self.tmp / "copia.git"), "rev-parse", "-q", "--verify", ramo],
                              capture_output=True, text=True).stdout.strip()

    def file_copia(self, ramo, nome):
        return git(self.tmp / "copia.git", "show", f"{ramo}:{nome}")

    def leggi(self, nome):
        return (self.casa / nome).read_text(encoding="utf-8")

    def zitto(self, funzione, *argomenti):
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            codice = funzione(*argomenti)
        return codice, uscita.getvalue()

    def partiti(self, *verbi):
        """I comandi git partiti davvero che contengono uno dei verbi (clone, push, fetch, archive…)."""
        return [c for c in self.gh.git if c[0] == "git" and set(verbi) & set(c)]


class GiroDiMainTest(Banco):
    def test_lavoro_pulito_mandato_e_in_attesa(self):
        prima = self.copia()
        codice, _ = self.zitto(giro.giro)
        self.assertEqual(codice, 0)
        self.assertNotEqual(self.copia(), prima)
        self.assertEqual(self.file_copia("main", "a.py"), "print('ciao')")
        self.assertIn("CI: IN CORSO", self.leggi("stato.txt"))
        self.assertEqual(self.leggi("ultimo_pubblico.txt").strip(), self.copia())
        self.assertEqual(self.leggi("ultimo_sha.txt").strip(), git(self.privato, "rev-parse", "HEAD"))
        self.assertEqual(self.leggi("scansione.txt").strip(), "niente da segnalare")
        # stesso main: si legge solo l'esito, nessun invio nuovo
        inviato = self.copia()
        self.gh.giri = [{"databaseId": 1, "status": "in_progress", "conclusion": None, "url": "giro-1"}]
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.copia(), inviato)
        self.assertIn("giro-1", self.leggi("stato.txt"))

    def test_chiave_finta_non_mandata_con_motivo(self):
        self.scrivi_e_invia({"conf.py": f"T = '{CHIAVE}'\n"})
        prima = self.copia()
        codice, uscita = self.zitto(giro.giro)
        self.assertEqual(codice, 2)
        self.assertEqual(self.copia(), prima)
        self.assertIn("NON PUBBLICATO", self.leggi("stato.txt"))
        self.assertIn("token-github: 1", uscita)
        self.assertIn("conf.py:1", self.leggi("scansione.txt"))
        self.assertNotIn(CHIAVE, self.leggi("scansione.txt"))
        self.assertTrue(self.leggi("notificato.txt").startswith("blocco "))

    def test_dato_privato_finto_non_mandato(self):
        (self.casa / "privati.txt").write_text("# commento\nab\nnomefinto\n", encoding="utf-8")
        self.scrivi_e_invia({"doc.md": "scritto da NomeFinto\n"})
        prima = self.copia()
        self.assertEqual(self.zitto(giro.giro)[0], 2)
        self.assertEqual(self.copia(), prima)
        self.assertIn("dato-tuo", self.leggi("scansione.txt"))

    def test_parola_privata_sostituita_e_vietata(self):
        (self.casa / "parole-private.txt").write_text("# parola<TAB>sostituto\nCognomefinto\tUtente\nx\n"
                                                      "solofinto\n", encoding="utf-8")
        self.assertEqual(giro.parole_private(), [("Cognomefinto", "Utente"), ("solofinto", "dato-privato")])
        self.scrivi_e_invia({"doc.md": "firmato COGNOMEFINTO\n"})
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.file_copia("main", "doc.md"), "firmato Utente")
        self.assertEqual(giro.personali()["solofinto"], "parola-vietata")

    def test_giro_rosso_con_il_motivo(self):
        self.gh.giri = [{"databaseId": 9, "status": "completed", "conclusion": "failure", "url": "giro-9"}]
        self.gh.lavori = [{"id": 3, "steps": []}, {"id": 4, "steps": [1]}]
        self.gh.note = [{"message": "fatturazione ferma"}]
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        stato = self.leggi("stato.txt")
        self.assertIn("CI: ROSSO", stato)
        self.assertIn("giro-9 — non partito: fatturazione ferma", stato)
        self.assertTrue(self.leggi("notificato.txt").startswith("rosso "))

    def test_motivo_illeggibile_resta_rosso(self):
        self.gh.giri = [{"databaseId": 9, "status": "completed", "conclusion": "failure", "url": "giro-9"}]
        self.gh.lavori, self.gh.note = [{"id": 3}], [{}]
        self.assertEqual(giro.esito_ci("abc"), ("rosso", "giro-9"))

    def test_senza_parole_private_si_ferma_prima_di_tutto(self):
        """Il programma di prima toglieva sempre le sue due parole: senza l'elenco il cancello resta chiuso."""
        prima = self.copia()
        for contenuto in (None, "", "# solo un commento\nab\n", "unasolaparola\tUtente\n"):
            with self.subTest(contenuto=contenuto):
                foglio = self.casa / "parole-private.txt"
                foglio.unlink(missing_ok=True)
                (self.casa / "notificato.txt").unlink(missing_ok=True)
                if contenuto is not None:
                    foglio.write_text(contenuto, encoding="utf-8")
                self.gh.git.clear()
                codice, uscita = self.zitto(giro.giro)
                self.assertEqual(codice, 1)
                self.assertEqual(self.copia(), prima)
                self.assertEqual(self.partiti("clone", "push", "fetch", "archive", "commit"), [])
                self.assertEqual(self.gh.comandi, [])
                stato = self.leggi("stato.txt")
                self.assertIn("FERMO, niente invio", stato)
                self.assertIn("parole-private.txt", stato)
                self.assertIn(f"ne ho trovate {0 if 'unasola' not in (contenuto or '') else 1}", stato)
                self.assertIn(giro.RIPROVO, uscita)
                self.assertTrue(self.leggi("notificato.txt").startswith("fermo "))
                self.assertFalse((self.casa / "ultimo_sha.txt").exists())
        # con il foglio a posto riparte da solo
        (self.casa / "parole-private.txt").write_text(PAROLE_FINTE, encoding="utf-8")
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertNotEqual(self.copia(), prima)

    def test_senza_parole_private_si_ferma_anche_in_prova(self):
        (self.casa / "parole-private.txt").unlink()
        with mock.patch.object(giro, "PROVA", True):
            self.assertEqual(self.zitto(giro.giro)[0], 1)
        self.assertIn("FERMO, niente invio", self.leggi("stato.txt"))
        self.assertNotIn("scanner: pulito", self.leggi("stato.txt"))
        self.assertEqual(self.partiti("clone", "push", "fetch"), [])

    def test_due_parole_bastano_e_vengono_tolte_e_vietate(self):
        self.assertEqual(giro.MINIMO_PAROLE, 2)
        self.scrivi_e_invia({"doc.md": "firmato PAROLAFINTA sulla Retefinta\n"})
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.file_copia("main", "doc.md"), "firmato Utente sulla rete-di-prova")
        self.assertEqual({v for v in giro.personali().values()}, {"parola-vietata"})

    def test_parola_privata_rimasta_blocca(self):
        """Se una parola privata resta nel lavoro dopo la sostituzione (qui: nel nome di un file) niente invio."""
        self.scrivi_e_invia({"appunti-parolafinta.md": "niente di strano\n"})
        prima = self.copia()
        self.assertEqual(self.zitto(giro.giro)[0], 2)
        self.assertEqual(self.copia(), prima)
        self.assertIn("parola-vietata", self.leggi("scansione.txt"))

    def test_giro_verde_e_giro_non_finito(self):
        self.gh.giri = [{"databaseId": 7, "status": "completed", "conclusion": "success", "url": "giro-7"}]
        self.assertEqual(giro.esito_ci("abc"), ("verde", "giro-7"))
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertIn("CI: VERDE", self.leggi("stato.txt"))
        self.assertFalse((self.casa / "notificato.txt").exists())
        for non_finito in ("in_progress", "queued", "waiting", "requested", "pending"):
            self.gh.giri = [{"databaseId": 8, "status": non_finito, "conclusion": None, "url": "giro-8"}]
            self.assertEqual(giro.esito_ci("abc"), ("in corso", "giro-8"), non_finito)
        # un giro non finito non è mai «rosso», nemmeno se GitHub scrive già una conclusione
        self.gh.giri = [{"databaseId": 8, "status": "in_progress", "conclusion": "failure", "url": "giro-8"}]
        self.assertEqual(giro.esito_ci("abc"), ("in corso", "giro-8"))
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertIn("CI: IN CORSO", self.leggi("stato.txt"))
        self.assertFalse((self.casa / "notificato.txt").exists())

    def test_giro_di_main_legge_tutti_i_giri_senza_filtro(self):
        self.gh.giri_di = {None: [{"databaseId": 1, "status": "completed", "conclusion": "success", "url": "tutti"}],
                           "pull_request": [{"databaseId": 2, "status": "completed", "conclusion": "failure", "url": "pr"}]}
        self.assertEqual(giro.esito_ci("abc"), ("verde", "tutti"))
        self.assertEqual(giro.esito_ci("abc", "pull_request")[0], "rosso")
        chiesto = self.gh.comandi[0]
        self.assertEqual(chiesto[chiesto.index("--commit") + 1], "abc")
        self.assertNotIn("--event", chiesto)
        # GitHub mette per primo il giro più nuovo: è quello che conta, anche se uno più vecchio era rosso
        self.gh.giri_di = {None: self.gh.giri_di[None] + self.gh.giri_di["pull_request"]}
        self.assertEqual(giro.esito_ci("abc"), ("verde", "tutti"))

    def test_giro_saltato_non_conta(self):
        """«Allarme rami» saltato in testa alla lista non fa scrivere rosso: conta il giro vero dietro (17/12/2026)."""
        saltato = {"databaseId": 5, "status": "completed", "conclusion": "skipped", "url": "allarme"}
        self.gh.giri = [saltato, {"databaseId": 6, "status": "completed", "conclusion": "success", "url": "ci"}]
        self.assertEqual(giro.esito_ci("abc"), ("verde", "ci"))
        self.gh.giri = [saltato, {"databaseId": 6, "status": "completed", "conclusion": "failure", "url": "ci"}]
        self.gh.lavori, self.gh.note = [{"id": 3}], [{}]
        self.assertEqual(giro.esito_ci("abc"), ("rosso", "ci"))
        self.gh.giri = [saltato, {"databaseId": 6, "status": "in_progress", "conclusion": None, "url": "ci"}]
        self.assertEqual(giro.esito_ci("abc"), ("in corso", "ci"))
        self.gh.giri = [saltato]  # solo saltati: il giro vero non è ancora comparso
        self.assertEqual(giro.esito_ci("abc"), ("in corso", "il giro non compare ancora"))

    def test_rosso_con_lavori_partiti_e_senza_nota(self):
        self.gh.giri = [{"databaseId": 9, "status": "completed", "conclusion": "cancelled", "url": "giro-9"}]
        self.gh.lavori, self.gh.note = [{"id": 3, "steps": []}, {"id": 4, "steps": []}], []
        self.assertEqual(giro.esito_ci("abc"), ("rosso", "giro-9"))

    def test_main_uguale_senza_copia_nota_e_copia_gia_uguale(self):
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        inviato = self.copia()
        (self.casa / "ultimo_pubblico.txt").write_text("\n", encoding="utf-8")  # stesso main, ma non so quale copia
        self.gh.comandi.clear()
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.gh.comandi, [])
        (self.casa / "ultimo_sha.txt").unlink()  # rifà il giro: la copia è già uguale, nessun commit nuovo
        self.gh.git.clear()
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.copia(), inviato)
        self.assertEqual(self.partiti("push", "commit"), [])
        self.assertEqual(self.leggi("ultimo_pubblico.txt").strip(), inviato)

    def test_prova_non_manda_niente(self):
        prima = self.copia()
        with mock.patch.object(giro, "PROVA", True):
            self.assertEqual(self.zitto(giro.giro)[0], 0)
            giro.avvisa("chiave", "testo")
        self.assertEqual(self.copia(), prima)
        stato = self.leggi("stato.txt")
        self.assertIn("PROVA: nessun invio", stato)
        self.assertIn("scanner: pulito", stato)
        self.assertFalse((self.casa / "notificato.txt").exists())

    def test_copia_con_cartelle_collegamenti_e_file_binari(self):
        (self.privato / "dir").mkdir()
        os.symlink("a.py", self.privato / "collegamento")
        os.symlink("dir", self.privato / "cartella-collegata")
        (self.privato / "dati.bin.txt").write_bytes(b"\x00\x01")
        (self.privato / "latino.txt").write_bytes(b"caf\xe9")
        self.scrivi_e_invia({"dir/b.md": "Titolare\n"})
        self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.assertEqual(self.file_copia("main", "dir/b.md"), "Titolare")
        self.scrivi_e_invia({"dir/c.md": "altro\n"})
        self.assertEqual(self.zitto(giro.giro)[0], 0)  # la copia ha già cartelle e collegamenti da togliere
        self.assertEqual(self.file_copia("main", "collegamento"), "a.py")


class CandidataTest(Banco):
    def test_lavoro_pulito_mandato_e_in_attesa(self):
        albero = self.scrivi_e_invia({"b.py": "x = 2\n"}, ramo="lavoro")
        codice, uscita = self.zitto(giro.candidata, albero, "sviluppo", "Per: provare")
        self.assertEqual(codice, 3)
        self.assertTrue(self.copia("sviluppo"))
        self.assertEqual(self.file_copia("sviluppo", "b.py"), "x = 2")
        self.assertIn("pr: 5", uscita)
        stato = self.leggi("stato-candidata.txt")
        self.assertIn(f"candidata: {self.copia('sviluppo')}", stato)
        self.assertIn("CI della copia IN CORSO", stato)
        creata = [c for c in self.gh.comandi if c[1:3] == ["pr", "create"]][0]
        self.assertEqual(creata[creata.index("--title") + 1], "Per: provare")
        # chiamata di nuovo: già inviato, nessun commit nuovo, titolo aggiornato sulla PR che c'è
        inviato = self.copia("sviluppo")
        self.gh.giri = [{"databaseId": 2, "status": "completed", "conclusion": "success", "url": "giro-2"}]
        codice, uscita = self.zitto(giro.candidata, albero, "sviluppo", "Per: provare")
        self.assertEqual((codice, self.copia("sviluppo")), (0, inviato))
        self.assertIn("CI della copia VERDE: giro-2", uscita)
        self.assertTrue(any(c[1:3] == ["pr", "edit"] for c in self.gh.comandi))

    def test_giro_rosso(self):
        self.scrivi_e_invia({"dir/x.md": "x\n"})  # il main della copia avrà una cartella da togliere
        albero = self.scrivi_e_invia({"b.py": "x = 3\n"}, ramo="lavoro")
        self.gh.giri = [{"databaseId": 2, "status": "completed", "conclusion": "failure", "url": "giro-r"}]
        codice, uscita = self.zitto(giro.candidata, albero, "casa/prova-1", "")
        self.assertEqual(codice, 1)
        self.assertIn("CI della copia ROSSO: giro-r", uscita)
        self.assertTrue(self.copia("casa/prova-1"))
        self.assertIn("Verde per: un lavoro della casa", sum(self.gh.comandi, []))

    def test_chiave_finta_non_mandata(self):
        albero = self.scrivi_e_invia({"k.py": f"K = '{CHIAVE}'\n"}, ramo="lavoro")
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 2)
        self.assertIn("NON inviato", uscita)
        self.assertEqual(self.copia("sviluppo"), "")
        self.assertIn("k.py:1", self.leggi("scansione-candidata.txt"))

    def test_main_della_copia_non_aggiornato(self):
        albero = git(self.privato, "rev-parse", "HEAD^{tree}")
        self.scrivi_e_invia({"conf.py": f"T = '{CHIAVE}'\n"})
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 2)
        self.assertIn("il main della copia non è aggiornato", uscita)

    def test_giro_non_finito_e_in_corso_con_uscita_3(self):
        albero = self.scrivi_e_invia({"b.py": "x = 5\n"}, ramo="lavoro")
        self.gh.giri = [{"databaseId": 4, "status": "in_progress", "conclusion": None, "url": "giro-4"}]
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 3)
        self.assertIn("CI della copia IN CORSO: giro-4", uscita)
        self.assertIn("CI della copia IN CORSO: giro-4", self.leggi("stato-candidata.txt"))

    def test_legge_solo_il_giro_della_richiesta_di_unione(self):
        """Per lo stesso commit partono due giri (push e pull_request): conta solo quello della richiesta."""
        albero = self.scrivi_e_invia({"b.py": "x = 6\n"}, ramo="lavoro")
        verde = [{"databaseId": 1, "status": "completed", "conclusion": "success", "url": "giro-pr"}]
        rosso = [{"databaseId": 2, "status": "completed", "conclusion": "failure", "url": "giro-push"}]
        self.gh.giri_di = {"pull_request": verde, None: verde + rosso, "push": rosso}
        self.gh.giri = rosso
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 0)
        self.assertIn("CI della copia VERDE: giro-pr", uscita)
        self.gh.giri_di = {"pull_request": rosso, None: verde, "push": verde}
        self.gh.giri = verde
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 1)
        self.assertIn("CI della copia ROSSO: giro-push", uscita)
        chiesti = [c for c in self.gh.comandi if c[1:3] == ["run", "list"] and "--event" in c]
        self.assertEqual({c[c.index("--event") + 1] for c in chiesti}, {"pull_request"})
        self.assertEqual({c[c.index("--commit") + 1] for c in chiesti}, {self.copia("sviluppo")})

    def test_senza_parole_private_non_manda_niente(self):
        albero = self.scrivi_e_invia({"b.py": "x = 7\n"}, ramo="lavoro")
        (self.casa / "parole-private.txt").unlink()
        prima = self.copia()
        self.gh.git.clear()
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 1)
        self.assertEqual((self.copia(), self.copia("sviluppo")), (prima, ""))
        self.assertEqual(self.partiti("clone", "push", "fetch", "archive"), [])
        self.assertEqual(self.gh.comandi, [])
        self.assertTrue(uscita.strip().splitlines()[-1].startswith("FERMO, niente invio"))
        self.assertIn(giro.RIPROVO, uscita)
        self.assertIn("FERMO, niente invio", self.leggi("stato-candidata.txt"))
        self.assertNotIn("candidata:", self.leggi("stato-candidata.txt"))

    def test_richiesta_gia_aperta_senza_titolo_non_la_tocca(self):
        albero = self.scrivi_e_invia({"b.py": "x = 8\n"}, ramo="lavoro")
        self.gh.pr = [{"number": 9}]
        codice, uscita = self.zitto(giro.candidata, albero)
        self.assertEqual(codice, 3)
        self.assertIn("pr: 9", uscita)
        self.assertEqual([c for c in self.gh.comandi if c[1:3] in (["pr", "edit"], ["pr", "create"])], [])

    def test_albero_o_ramo_non_validi(self):
        self.assertEqual(self.zitto(giro.candidata, "xyz")[0], 1)
        self.assertIn("albero non valido", self.leggi("stato-candidata.txt"))
        self.assertEqual(self.zitto(giro.candidata, "a" * 40, "main")[0], 1)
        self.assertIn("ramo della copia non valido", self.leggi("stato-candidata.txt"))


class AvvioTest(Banco):
    def test_main_giro_e_candidata(self):
        albero = self.scrivi_e_invia({"c.py": "x = 4\n"}, ramo="lavoro")
        with mock.patch.dict(os.environ), mock.patch.object(giro.sistema, "nome", return_value="mac"):
            os.environ["PATH"] = "/usr/bin:/bin"
            self.assertEqual(self.zitto(giro.main, [])[0], 0)
            self.assertIn("/opt/homebrew/bin", os.environ["PATH"].split(os.pathsep))
            self.assertEqual(os.environ["GIT_TERMINAL_PROMPT"], "0")
            self.assertEqual(self.zitto(giro.main, ["--candidata", albero, "--titolo", "Per: x"])[0], 3)
            self.assertEqual(self.zitto(giro.main, ["--candidata", albero, "--ramo"])[0], 1)
            self.assertEqual(self.zitto(giro.main, ["--prova", "--candidata", albero])[0], 1)
        self.assertIn("--candidata non si usa con --prova", self.leggi("stato-candidata.txt"))

    def test_su_linux_il_percorso_del_mac_non_si_aggiunge(self):
        with mock.patch.dict(os.environ), mock.patch.object(giro.sistema, "nome", return_value="linux"):
            os.environ["PATH"] = "/usr/bin:/bin"
            self.assertEqual(self.zitto(giro.main, [])[0], 0)
            self.assertEqual(os.environ["PATH"], "/usr/bin:/bin")

    def test_un_giro_alla_volta(self):
        with open(self.casa / ".blocco", "w") as blocco, mock.patch.dict(os.environ):
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.zitto(giro.main, [])[0], 0)
            self.assertEqual(self.zitto(giro.main, ["--candidata", "a" * 40])[0], 3)

    def test_errore_scritto_e_avvisato_una_volta(self):
        notifiche = []
        with mock.patch.object(giro, "PRIVATO", str(self.tmp / "manca")), mock.patch.dict(os.environ), \
                mock.patch.object(giro.notifica_mac, "manda", side_effect=lambda c, e, **k: notifiche.append(c)):
            codice, uscita = self.zitto(giro.main, ["--candidata", "a" * 40])
            self.zitto(giro.main, ["--candidata", "a" * 40])
        self.assertEqual(codice, 1)
        self.assertIn("errore:", uscita)
        self.assertIn("ERRORE:", self.leggi("stato.txt"))
        self.assertEqual(len(notifiche), 1)
        self.assertEqual(notifiche[0][-1], giro.TITOLO_AVVISO)

    def test_errore_con_uno_spazio_in_fondo_avvisa_una_volta(self):
        """La chiave sono le prime 80 lettere dell'errore: l'ottantesima può essere uno spazio."""
        chiave = "errore " + "x" * 72 + " "
        self.assertEqual(len(chiave), 80)
        notifiche = []
        with mock.patch.object(giro.notifica_mac, "manda", side_effect=lambda c, e, **k: notifiche.append(c)):
            giro.avvisa(chiave, "testo")
            giro.avvisa(chiave, "testo")
            self.assertEqual(len(notifiche), 1)
            giro.avvisa("errore " + "y" * 72 + " ", "testo")
        self.assertEqual(len(notifiche), 2)

    def test_errore_nel_giro_di_main_esce_1_senza_riga_per_la_promozione(self):
        with mock.patch.object(giro, "PRIVATO", str(self.tmp / "manca")), mock.patch.dict(os.environ):
            codice, uscita = self.zitto(giro.main, [])
        self.assertEqual(codice, 1)
        self.assertIn(giro.RIPROVO, uscita)
        self.assertNotIn("\nerrore:", uscita)

    def test_main_senza_parole_private_esce_1(self):
        (self.casa / "parole-private.txt").unlink()
        with mock.patch.dict(os.environ):
            self.assertEqual(self.zitto(giro.main, [])[0], 1)
            codice, uscita = self.zitto(giro.main, ["--candidata", "a" * 40])
        self.assertEqual(codice, 1)
        self.assertIn(giro.RIPROVO, uscita)
        self.assertEqual(self.partiti("clone", "push"), [])

    def test_notifica_senza_osascript_non_rompe(self):
        with mock.patch.object(giro.notifica_mac, "manda", side_effect=OSError):
            giro.avvisa("k", "testo")
        self.assertEqual(self.leggi("notificato.txt").strip(), "k")

    def test_avvio_come_programma(self):
        with mock.patch.dict(os.environ, {"PUBBLICO_GIRO_CARTELLA": str(self.casa)}), \
                mock.patch.object(sys, "argv", ["pubblico_giro", "--candidata", "non-valido"]), \
                mock.patch.dict(sys.modules), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.pubblico_giro", None)
            runpy.run_module("tools.pubblico_giro", run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)
        self.assertIn("albero non valido", self.leggi("stato-candidata.txt"))


class TestiTest(unittest.TestCase):
    def test_spiega_rete_o_errore(self):
        self.assertIn("GitHub non ha risposto", giro.spiega(RuntimeError("Connection reset")))
        self.assertIn("GitHub non ha risposto", giro.spiega(subprocess.TimeoutExpired("gh", 1)))
        self.assertIn("si è fermato per un errore", giro.spiega(ValueError("altro")))

    def test_titolo_sicuro(self):
        self.assertEqual(giro.titolo_sicuro("  Per:   Titolare vede  ", "x"), "Per: Titolare vede")
        for cattivo in ("", "a" * 121, "/home/u/x", "scrivi a" + " a" + "@" + "b.it", "vedi https://x"):
            self.assertEqual(giro.titolo_sicuro(cattivo, "predefinito"), "predefinito")

    def test_sostituzioni(self):
        ufficio = giro.UFFICIO_VERO
        self.assertEqual(giro.sostituisci("tests/test_ufficio_host.py", ufficio),
                         giro.scanner.UFFICIO_FINTO + ":8765")
        self.assertEqual(giro.sostituisci("altro.py", ufficio), ufficio)
        self.assertEqual(giro.sostituisci(".github/workflows/ci.yml", "gian1191_ai-software-house"),
                         "gian1191_ai-software-house-ci")
        self.assertEqual(giro.sostituisci("a", "pc.tail" + "0a1b2c.ts.net e tail" + "0a1b2c"),
                         "macbook.esempio.ts.net e esempio")
        self.assertEqual(giro.sostituisci("a", "~/progetti/mio-progetto x relay-privato"),
                         "~/progetti/mio-progetto x relay-privato")
        with mock.patch.object(giro, "CASA_UTENTE", CASA_MAC):
            self.assertEqual(giro.sostituisci("a", CASA_MAC + "/x"), "/Users/utente/x")
        with mock.patch.object(giro, "CASA_UTENTE", CASA_LINUX):  # O05: anche su Linux, dove sta in /home
            self.assertEqual(giro.sostituisci("a", f"cd {CASA_LINUX}/x && ls {CASA_LINUX}"), "cd /home/utente/x && ls /home/utente")
            self.assertEqual(giro.sostituisci("a", CASA_LINUX + "na/x"), CASA_LINUX + "na/x")  # un altro nome, più lungo
            self.assertEqual(list(giro.scanner.casi_nel_testo(giro.sostituisci("a", CASA_LINUX + "/x"), "a", [])), [])
            self.assertEqual([c[0] for c in giro.scanner.casi_nel_testo(CASA_LINUX + "/x", "a", [])], ["cartella-utente"])
        with mock.patch.object(giro, "CASA_UTENTE", "/root"):
            self.assertEqual(giro.sostituisci("a", "/root/x"), "/root/x")
        self.assertEqual(giro.sostituisci("a", "Ciao Cognomefinto", [("cognomefinto", "Utente")]), "Ciao Utente")


class TitoloConLeParolePrivateTest(Banco):
    """K81: il titolo che va nella copia pubblica passa dallo stesso controllo dei file, parole private comprese."""

    def titolo(self, frase, predefinito="Lavoro della casa"):
        with contextlib.redirect_stderr(io.StringIO()) as registro:
            uscita = giro.titolo_sicuro(frase, predefinito)
        return uscita, registro.getvalue()

    def test_parola_privata_in_mezzo_con_maiuscole_o_punteggiatura_da_il_titolo_generico(self):
        for frase in ("Per: sistemare parolafinta nel giro", "Per: sistemare PAROLAFINTA nel giro",
                      "Per: vedere la (Retefinta), poi il resto", "Per: vedere la retefinta."):
            titolo, registro = self.titolo(frase)
            self.assertEqual(titolo, "Lavoro della casa", frase)
            self.assertIn("parola-vietata", registro)
            self.assertNotIn("parolafinta", registro.lower())
            self.assertNotIn("retefinta", registro.lower())

    def test_dato_scritto_in_privati_e_regole_dello_scanner_danno_il_titolo_generico(self):
        (self.casa / "privati.txt").write_text("nomefinto\n", encoding="utf-8")
        titolo, registro = self.titolo("Per: il lavoro di NomeFinto")
        self.assertEqual((titolo, "nomefinto" in registro.lower()), ("Lavoro della casa", False))
        self.assertIn("dato-tuo", registro)
        self.assertEqual(self.titolo("Per: chiamare il +39 333 " + "1234567")[0], "Lavoro della casa")

    def test_frase_pulita_resta_uguale_e_senza_registro(self):
        self.assertEqual(self.titolo("Per: leggere i dati salvati dall'app"),
                         ("Per: leggere i dati salvati dall'app", ""))

    def test_la_richiesta_della_copia_non_riceve_la_parola_privata(self):
        albero = self.scrivi_e_invia({"b.py": "x = 5\n"}, ramo="lavoro")
        with contextlib.redirect_stderr(io.StringIO()):
            codice, _ = self.zitto(giro.candidata, albero, "casa/prova-2", "Verde per: il lavoro di Parolafinta")
        self.assertEqual(codice, 3)
        creata = [c for c in self.gh.comandi if c[1:3] == ["pr", "create"]][0]
        self.assertEqual(creata[creata.index("--title") + 1], "Verde per: un lavoro della casa")
        messaggio = git(self.tmp / "copia.git", "log", "-1", "--format=%B", "casa/prova-2")
        self.assertNotIn("parolafinta", messaggio.lower())

    def test_la_richiesta_gia_aperta_non_riceve_la_parola_privata(self):
        """K89: la richiesta nella copia c'è già e le si cambia solo il titolo (gh pr edit)."""
        albero = self.scrivi_e_invia({"b.py": "x = 6\n"}, ramo="lavoro")
        self.gh.pr = [{"number": 9}]
        with contextlib.redirect_stderr(io.StringIO()):
            self.zitto(giro.candidata, albero, "casa/prova-3", "Verde per: il lavoro di Parolafinta")
        cambiate = [c for c in self.gh.comandi if c[1:3] == ["pr", "edit"]]
        self.assertEqual([c[c.index("--title") + 1] for c in cambiate], ["Promozione in main (automatica)"])
        self.assertNotIn("parolafinta", json.dumps(self.gh.comandi).lower())

    def test_parola_privata_scritta_in_un_altro_modo_da_il_titolo_generico(self):
        """K89: accento in più, segno invisibile o spazio speciale non fanno passare la parola nel titolo."""
        (self.casa / "privati.txt").write_text("Borgo Fint\u00e8llo\n", encoding="utf-8")
        for forma in ("parol\u00e0finta", "parola\u0300finta", "parola\u200bfinta", "borgo fintello",
                      "borgo\u00a0finte\u0300llo"):
            titolo, registro = self.titolo(f"Per: sistemare {forma} nel giro")
            self.assertEqual(titolo, "Lavoro della casa", ascii(forma))
            self.assertNotIn(forma, registro)


class ErroreDiFilaTest(Banco):
    """G40: il portiere scrive l'impronta dell'errore e da quanti giri di fila è lo stesso; un giro riuscito azzera."""

    def errore(self, dove="manca"):
        with mock.patch.object(giro, "PRIVATO", str(self.tmp / dove)), mock.patch.dict(os.environ):
            return self.zitto(giro.main, ["--candidata", "a" * 40])

    def conto(self):
        riga = [r for r in self.leggi("stato.txt").splitlines() if giro.RIPROVO in r][0]
        trovato = re.search(r"stesso errore da (\d+) giri di fila \(impronta ([0-9a-f]+)\)", riga)
        return int(trovato[1]), trovato[2]

    def test_sei_giri_uguali_poi_errore_diverso_poi_giro_riuscito(self):
        for volta in range(1, 8):
            codice, uscita = self.errore()
            self.assertEqual((codice, self.conto()[0]), (1, volta))
            self.assertIn(f"stesso errore da {volta} giri di fila", uscita)
        impronta = self.conto()[1]
        self.assertEqual(self.leggi(giro.FILE_ERRORI).strip(), f"candidata sviluppo\t{impronta}\t7")
        self.errore("altrove")  # errore diverso: il conto riparte
        self.assertEqual(self.conto()[0], 1)
        self.assertNotEqual(self.conto()[1], impronta)
        self.errore()
        self.assertEqual(self.conto(), (1, impronta))
        albero = self.scrivi_e_invia({"c.py": "x = 4\n"}, ramo="lavoro")
        with mock.patch.dict(os.environ):
            self.assertEqual(self.zitto(giro.main, ["--candidata", albero])[0], 3)  # giro riuscito: conto azzerato
        self.assertFalse((self.casa / giro.FILE_ERRORI).exists())
        self.errore()
        self.assertEqual(self.conto(), (1, impronta))

    def test_un_giro_di_main_riuscito_non_azzera_il_conto_della_candidata(self):
        # nota 1 del controllore sulla 953: il giro di main del Mac (ogni 20 minuti) azzerava il conto della sentinella
        for volta in range(1, 9):
            codice, uscita = self.errore()
            self.assertEqual((codice, self.conto()[0]), (1, volta))
            with mock.patch.dict(os.environ):
                self.assertEqual(self.zitto(giro.main, [])[0], 0)
        self.assertIn("stesso errore da 8 giri di fila", uscita)
        with mock.patch.dict(os.environ), mock.patch.object(giro, "PRIVATO", str(self.tmp / "manca")):
            self.zitto(giro.main, ["--candidata", "a" * 40, "--ramo", "casa/altro"])  # un altro chiamante: conto suo
        self.assertEqual(self.conto()[0], 1)
        self.assertEqual(self.errore()[0], 1)
        self.assertEqual(self.conto()[0], 9)

    def test_fermo_senza_parole_conta_come_errore_e_giro_occupato_non_azzera(self):
        (self.casa / "parole-private.txt").unlink()
        with mock.patch.dict(os.environ):
            for volta in (1, 2):
                codice, uscita = self.zitto(giro.main, ["--candidata", "a" * 40])
                self.assertEqual(codice, 1)
                self.assertIn(f"stesso errore da {volta} giri di fila", uscita)
            with open(self.casa / ".blocco", "w") as blocco:
                fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(self.zitto(giro.main, ["--candidata", "a" * 40])[0], 3)
        self.assertTrue(self.leggi(giro.FILE_ERRORI).strip().endswith("\t2"))

    def test_righe_vecchie_tolte_e_chiamanti_ricordati_al_massimo_cinquanta(self):
        vecchie = ["abc\t4", "righe\tsenza\tnumero"] + [f"candidata casa/r{n}\timp{n}\t2" for n in range(50)]
        (self.casa / giro.FILE_ERRORI).write_text("\n".join(vecchie) + "\n", encoding="utf-8")
        self.errore()
        righe = self.leggi(giro.FILE_ERRORI).splitlines()
        self.assertEqual(len(righe), giro.CONTI_TENUTI)
        self.assertEqual(righe[0], "candidata casa/r1\timp1\t2")  # la più vecchia è uscita
        self.assertTrue(righe[-1].startswith("candidata sviluppo\t"))
        with mock.patch.dict(os.environ):
            self.assertEqual(self.zitto(giro.main, [])[0], 0)  # il giro di main non tocca i conti degli altri
        self.assertEqual(len(self.leggi(giro.FILE_ERRORI).splitlines()), giro.CONTI_TENUTI)

    def test_in_prova_il_conto_non_si_tocca(self):
        (self.casa / giro.FILE_ERRORI).write_text("abc\t4\n", encoding="utf-8")
        with mock.patch.dict(os.environ):
            self.assertEqual(self.zitto(giro.main, ["--prova"])[0], 0)
            with mock.patch.object(giro, "PRIVATO", str(self.tmp / "manca")):
                self.assertEqual(self.zitto(giro.main, ["--prova"])[0], 1)
        self.assertEqual(self.leggi(giro.FILE_ERRORI), "abc\t4\n")
        self.assertIn("stesso errore da 1 giri di fila", self.leggi("stato.txt"))

    def test_impronta_uguale_se_cambiano_solo_numeri_commit_e_cartelle_temporanee(self):
        uno = giro.impronta_errore("git clone non riuscito: /tmp/pubblico-candidata-ab12_x/copia 12 " + "e" * 40)
        due = giro.impronta_errore("git clone non riuscito: /tmp/pubblico-candidata-zz99/copia 345 " + "0f" * 20)
        self.assertEqual(uno, due)
        self.assertNotEqual(uno, giro.impronta_errore("git push non riuscito: /tmp/pubblico-candidata-ab12/copia"))

    def test_la_sentinella_legge_la_riga_del_portiere(self):
        from tools import sentinella_sviluppo
        codice, uscita = self.errore()
        trovato = sentinella_sviluppo.FERMO_DA.search(uscita)
        self.assertEqual((int(trovato[1]), trovato[2]), self.conto())


class AvvisoDelloScannerTest(Banco):
    """G40: quando lo scanner blocca, l'avviso dice quanti casi, dove sta l'elenco e i primi tre (mai il valore)."""

    CINQUE = {f"k{n}.py": f"K = '{CHIAVE}'\n" for n in range(5)}

    def notifiche(self, funzione, *argomenti):
        mandate = []
        with mock.patch.object(giro.notifica_mac, "manda", side_effect=lambda c, e, **k: mandate.append(c[-2])):
            codice, uscita = self.zitto(funzione, *argomenti)
        return codice, uscita, mandate

    def primi_tre(self, testo):
        return [n for n in range(5) if f"k{n}.py:1" in testo]

    def test_giro_di_main_avvisa_con_i_primi_tre_casi(self):
        self.scrivi_e_invia(self.CINQUE)
        codice, _, mandate = self.notifiche(giro.giro)
        self.assertEqual((codice, len(mandate)), (2, 1))
        self.assertIn("5 casi", mandate[0])
        self.assertIn("scansione.txt", mandate[0])
        self.assertEqual(len(self.primi_tre(mandate[0])), 3)
        self.assertNotIn(CHIAVE, mandate[0])
        self.assertNotIn(CHIAVE[:12], mandate[0])

    def test_candidata_bloccata_dice_i_primi_tre_casi_nell_ultima_riga(self):
        albero = self.scrivi_e_invia(self.CINQUE, ramo="lavoro")
        codice, uscita, _ = self.notifiche(giro.candidata, albero)
        ultima = uscita.strip().splitlines()[-1]
        self.assertEqual(codice, 2)
        self.assertIn("5 casi", ultima)
        self.assertIn("scansione-candidata.txt", ultima)
        self.assertEqual(len(self.primi_tre(ultima)), 3)
        self.assertNotIn(CHIAVE, uscita)

    def test_caso_nel_nome_di_un_file_non_mostra_il_nome(self):
        casi = [("parola-vietata", "Segretofinto.md", 0, "S***", "i1"), ("token-github", "a.py", 4, "g***", "i2"),
                ("dato-tuo", "b.md", 2, "d***", "i3"), ("dato-tuo", "c.md", 9, "d***", "i4")]
        testo = giro.primi_casi(casi)
        self.assertNotIn("Segretofinto", testo)
        self.assertIn("nel nome o nel tipo di un file (parola-vietata)", testo)
        self.assertIn("a.py:4 (token-github)", testo)
        self.assertIn("b.md:2", testo)
        self.assertNotIn("c.md", testo)
        self.assertNotIn("***", testo)


if __name__ == "__main__":
    unittest.main()
