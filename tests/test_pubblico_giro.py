"""Il portiere della copia pubblica (tools/pubblico_giro.py) con un archivio git finto e una copia pubblica finta.

Nessuna rete: la copia pubblica è un archivio git in una cartella, GitHub (gh) è finto.
I valori finti sono composti a pezzi: questo file va anche nella copia pubblica.
"""
import contextlib
import fcntl
import io
import json
import os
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


def git(cartella, *argomenti):
    return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *argomenti],
                          cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()


class GitHubFinto:
    """Risponde ai comandi gh come farebbe GitHub, senza rete."""

    def __init__(self):
        self.giri, self.pr, self.lavori, self.note, self.comandi = [], [], [], [], []
        self.vero = giro.esegui

    def __call__(self, comando, cwd=None, env=None):
        if comando[0] != "gh":
            return self.vero(comando, cwd=cwd, env=env)
        self.comandi.append(comando)
        if comando[1:3] == ["run", "list"]:
            return json.dumps(self.giri)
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
        with mock.patch.object(giro, "CASA_UTENTE", CASA_LINUX):
            self.assertEqual(giro.sostituisci("a", CASA_LINUX + "/x"), CASA_LINUX + "/x")
        self.assertEqual(giro.sostituisci("a", "Ciao Cognomefinto", [("cognomefinto", "Utente")]), "Ciao Utente")


if __name__ == "__main__":
    unittest.main()
