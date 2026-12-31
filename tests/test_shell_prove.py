# prova-di-regola
"""Prove degli script shell con comandi finti (launchctl, pmset, gh...): nessuna prova tocca il Mac vero.

Le copie degli script stanno in cartelle temporanee con lo stesso percorso relativo, così la copertura
(tools/copertura_shell.py) le riconosce. Gli script con `id -u` finto sono provati come root senza esserlo.
"""
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class Ambiente:
    """Cartella temporanea con HOME finta, comandi finti in bin/ e copie degli script."""

    def __init__(self, test: unittest.TestCase):
        self.dir = Path(tempfile.mkdtemp())
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.home = self.dir / "home"
        self.bin = self.dir / "bin"
        self.chiamate = self.dir / "chiamate.log"
        for c in (self.home, self.bin):
            c.mkdir()
        self.chiamate.write_text("", encoding="utf-8")

    def finto(self, nome: str, corpo: str = "") -> None:
        """Comando finto: scrive come è stato chiamato nel registro e poi esegue `corpo` (shell)."""
        file = self.bin / nome
        file.write_text(f'#!/bin/bash\necho "{nome} $*" >> "{self.chiamate}"\n{corpo}\n', encoding="utf-8")
        file.chmod(file.stat().st_mode | stat.S_IEXEC)

    def reale(self, *nomi: str) -> None:
        """Mette in bin/ i comandi veri (grep, awk...) perché gli script li cercano lì."""
        for nome in nomi:
            vero = shutil.which(nome)
            assert vero is not None, f"comando {nome} non trovato"
            (self.bin / nome).symlink_to(vero)

    def copia(self, script: str) -> Path:
        destinazione = self.dir / "repo" / script
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RADICE / script, destinazione)
        return destinazione

    def lancia(self, script: Path, *args: str, extra: dict | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}", **(extra or {})}
        return subprocess.run(["bash", str(script), *args], cwd=cwd or self.dir, env=env, capture_output=True, text=True, check=False)

    def registro(self) -> str:
        return self.chiamate.read_text(encoding="utf-8")


class TestInstallGitHooks(unittest.TestCase):
    def test_attiva_gli_hook_nel_repo(self):
        a = Ambiente(self)
        script = a.copia("tools/install_git_hooks.sh")
        repo = script.parent.parent
        (repo / "tools" / "git-hooks").mkdir()
        (repo / "tools" / "git-hooks" / "pre-push").write_text("#!/bin/sh\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        esito = a.lancia(script)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Hook attivati", esito.stdout)
        self.assertEqual(subprocess.run(["git", "config", "core.hooksPath"], cwd=repo, capture_output=True, text=True, check=False).stdout.strip(), "tools/git-hooks")


class TestKeepAwake(unittest.TestCase):
    def _ac(self, a, batteria, disabilitato):
        a.finto("pmset", f'case "$1" in -g) if [ "$2" = batt ]; then echo "{batteria}"; else echo " SleepDisabled {disabilitato}"; fi;; esac')
        script = a.copia("tools/keep-awake/ac-nosleep.sh")
        a.finto("logger")
        a.reale("grep", "awk")
        return script

    def test_in_carica_con_sonno_attivo_lo_disabilita(self):
        a = Ambiente(self)
        script = self._ac(a, "Now drawing from 'AC Power'", 0)
        esito = a.lancia(script, extra={"AC_NOSLEEP_BIN": str(a.bin)})
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("disablesleep 1", a.registro())
        self.assertIn("ac-nosleep disablesleep -> 1", a.registro())

    def test_a_batteria_lo_ripristina_e_se_gia_giusto_non_fa_nulla(self):
        a = Ambiente(self)
        script = self._ac(a, "Now drawing from 'Battery Power'", 1)
        a.lancia(script, extra={"AC_NOSLEEP_BIN": str(a.bin)})
        self.assertIn("disablesleep 0", a.registro())
        b = Ambiente(self)
        script = self._ac(b, "Now drawing from 'Battery Power'", "")
        b.lancia(script, extra={"AC_NOSLEEP_BIN": str(b.bin)})
        self.assertNotIn("disablesleep", b.registro())

    def test_install_e_uninstall(self):
        a = Ambiente(self)
        for comando in ("pmset", "install", "launchctl", "grep", "rm"):
            a.finto(comando)
        a.finto("id", 'echo 0')
        a.copia("tools/keep-awake/ac-nosleep.sh")
        installa = a.copia("tools/keep-awake/install.sh")
        esito = a.lancia(installa)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Fatto.", esito.stdout)
        self.assertIn("launchctl bootstrap system", a.registro())
        disinstalla = a.copia("tools/keep-awake/uninstall.sh")
        esito = a.lancia(disinstalla)
        self.assertIn("Ripristinato.", esito.stdout)
        self.assertIn("pmset -a disablesleep 0", a.registro())

    def test_senza_root_si_ferma(self):
        a = Ambiente(self)
        a.finto("id", "echo 501")
        for nome in ("install.sh", "uninstall.sh"):
            esito = a.lancia(a.copia(f"tools/keep-awake/{nome}"))
            self.assertEqual(esito.returncode, 1)
            self.assertIn("Lancia con sudo", esito.stdout)


class TestInstallatori(unittest.TestCase):
    def _repo(self, a):
        pulizia = a.copia("tools/pulizia_tutta_installa.sh")
        a.copia("tools/pulizia_automatica_installa.sh")
        shutil.copy(RADICE / "tools" / "pulizia_tutta.plist.esempio", pulizia.parent)
        subprocess.run(["git", "init", "-q"], cwd=pulizia.parent.parent, check=True)
        a.finto("launchctl")
        return pulizia

    def test_pulizia_tutta_installa_e_toglie(self):
        a = Ambiente(self)
        script = self._repo(a)
        (a.home / "Library" / "LaunchAgents").mkdir(parents=True)
        esito = a.lancia(script)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Pulizia tutta installata", esito.stdout)
        plist = a.home / "Library" / "LaunchAgents" / "com.ai-software-house.pulizia.plist"
        self.assertTrue(plist.exists())
        self.assertNotIn("__RADICE__", plist.read_text(encoding="utf-8"))
        esito = a.lancia(script, "togli")
        self.assertIn("Pulizia tutta tolta.", esito.stdout)
        self.assertFalse(plist.exists())
        self.assertIn("launchctl bootstrap", a.registro())

    def test_vecchio_nome_rimanda_al_nuovo(self):
        a = Ambiente(self)
        self._repo(a)
        (a.home / "Library" / "LaunchAgents").mkdir(parents=True)
        esito = a.lancia(a.dir / "repo" / "tools" / "pulizia_automatica_installa.sh", "togli")
        self.assertIn("Pulizia tutta tolta.", esito.stdout)

    def test_unioni_automatiche_installa_e_toglie(self):
        a = Ambiente(self)
        a.finto("launchctl")
        script = a.copia("tools/unioni-automatiche-installa.sh")
        esito = a.lancia(script)
        self.assertEqual(esito.returncode, 1)
        self.assertIn("Manca", esito.stdout)
        destino = script.parent  # la casa è quella in cui sta lo script, ovunque sia (O04d)
        (destino / "unioni_automatiche.sh").write_text("#!/bin/bash\n", encoding="utf-8")
        esito = a.lancia(script)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Attivo: controlla ogni 25 minuti", esito.stdout)
        plist = a.home / "Library" / "LaunchAgents" / "com.ai-software-house.unioni-automatiche.plist"
        self.assertIn("<integer>1500</integer>", plist.read_text(encoding="utf-8"))
        esito = a.lancia(script, "togli")
        self.assertIn("Unioni automatiche tolte.", esito.stdout)
        self.assertFalse(plist.exists())


class TestRamiLocaliPubblica(unittest.TestCase):
    def _casa(self, a, temi, *, rivedere="", tentativi="", revisore_ok=True, land_ok=True, casa_al_lavoro=False, lasciati=""):
        radice = a.dir / "casa"
        (radice / "runs" / "cotti-ordini").mkdir(parents=True)
        (radice / ".venv" / "bin").mkdir(parents=True)
        (radice / "tools").mkdir()
        for t in temi:
            (radice / "work" / t).mkdir(parents=True)
        python = radice / ".venv" / "bin" / "python"
        python.write_text(f'#!/bin/bash\ncase " $* " in *" --non-validi "*) ;; *" --lasciati "*) printf "%s" "{lasciati}";; *" tools.rami_locali "*) printf "%s\\n" {" ".join(temi)};; *" tools.revisore_cli "*) exit {0 if revisore_ok else 1};; esac\n', encoding="utf-8")  # B88: il Revisore ora parte con -P; G26: i nomi non validi a parte
        python.chmod(0o755)
        sync = radice / "tools" / "session_sync.sh"
        sync.write_text(f'#!/bin/bash\necho "sync $*" >> "{a.chiamate}"\n[ "$1" = land ] && exit {0 if land_ok else 1}\nexit 0\n', encoding="utf-8")
        sync.chmod(0o755)
        (radice / "runs" / "cotti-ordini" / "rami-da-rivedere.txt").write_text(rivedere, encoding="utf-8")
        (radice / "runs" / "cotti-ordini" / "rami-tentativi.txt").write_text(tentativi, encoding="utf-8")
        a.finto("git")
        a.finto("pgrep", "exit 0" if casa_al_lavoro else "exit 1")
        a.reale("date", "grep")
        return radice

    def _stato(self, radice):
        return (radice / "runs" / "cotti-ordini" / "rami-stato.txt").read_text(encoding="utf-8")

    def _lancia(self, a, radice, **altre):
        # G63: il giro è della casa, quindi senza i segni di Claude (la prova può girare dentro una sessione)
        extra = {"CASA_RADICE": str(radice), "CLAUDECODE": "", "CLAUDE_CODE_ENTRYPOINT": "", "SONAR_CORREZIONE": "", **altre}
        return a.lancia(a.copia("tools/rami_locali_pubblica.sh"), extra=extra, cwd=radice)

    def test_lavori_delle_sessioni_lasciati_alle_richieste(self):
        a = Ambiente(self)
        radice = self._casa(a, [], lasciati="due\ntre\n")
        self._lancia(a, radice)
        self.assertIn("non sono lavori della casa, li lascio alle richieste: due tre\n", self._stato(radice))
        self.assertNotIn("sync", a.registro())

    def test_se_land_direbbe_no_il_giro_si_ferma_subito(self):
        for altre, frase in (({"CLAUDECODE": "1"}, "lanciato da una sessione di Claude"), ({}, "Sonar è peggiorato")):
            with self.subTest(frase):
                a = Ambiente(self)
                radice = self._casa(a, ["uno"])
                if not altre:
                    (radice / "runs" / "sonar-blocco.txt").write_text("prova\n", encoding="utf-8")
                self._lancia(a, radice, **altre)
                self.assertIn(frase, self._stato(radice))
                self.assertNotIn("sync", a.registro())

    def test_pubblica_e_toglie_il_ramo(self):
        a = Ambiente(self)
        radice = self._casa(a, ["uno"])
        self._lancia(a, radice)
        self.assertIn("uno: pubblicato in main", self._stato(radice))
        self.assertIn("sync finish uno", a.registro())

    def test_ramo_da_rivedere_si_salta(self):
        a = Ambiente(self)
        radice = self._casa(a, ["uno"], rivedere="uno\n")
        self._lancia(a, radice)
        self.assertIn("già in rami-da-rivedere.txt, salto", self._stato(radice))

    def test_casa_al_lavoro_si_ferma(self):
        a = Ambiente(self)
        radice = self._casa(a, ["uno"], casa_al_lavoro=True)
        self._lancia(a, radice)
        self.assertIn("la casa sta lavorando", self._stato(radice))
        self.assertNotIn("giro rami finito", self._stato(radice))

    def test_revisore_non_approva(self):
        a = Ambiente(self)
        radice = self._casa(a, ["uno"], revisore_ok=False)
        self._lancia(a, radice)
        self.assertIn("il Revisore non ha approvato", self._stato(radice))
        self.assertIn("uno", (radice / "runs" / "cotti-ordini" / "rami-da-rivedere.txt").read_text(encoding="utf-8"))

    def test_pubblicazione_fallita_si_riprova_e_dopo_tre_volte_si_mette_da_parte(self):
        a = Ambiente(self)
        radice = self._casa(a, ["uno"], land_ok=False)
        self._lancia(a, radice)
        self.assertIn("riprovo al prossimo giro", self._stato(radice))
        b = Ambiente(self)
        radice = self._casa(b, ["uno"], land_ok=False, tentativi="uno\nuno\n")
        self._lancia(b, radice)
        self.assertIn("fallita 3 volte", self._stato(radice))


class TestUnioniAutomatiche(unittest.TestCase):
    def _giro(self, a, *, stop=None, eta_stop=0, tentativi="", lock=False, land="LIBERO:ok", casa=False, gh_auth=0, p211="CLOSED",
              rev211=0, aperte=0, allinea_stato=None, pr_stato=None, rami=True, extra=None):
        radice = a.dir / "repo"  # la casa è quella in cui sta la copia dello script
        d = radice / "runs" / "cotti-ordini"
        d.mkdir(parents=True)
        (radice / ".venv" / "bin").mkdir(parents=True)
        python = radice / ".venv" / "bin" / "python"
        python.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
        python.chmod(0o755)
        (d / "stato-land.sh").write_text(f'echo riga1\necho "{land}"\n', encoding="utf-8")
        if stop is not None:
            (d / "STOP-UNIONI.txt").write_text(stop, encoding="utf-8")
            os.utime(d / "STOP-UNIONI.txt", (time.time() - eta_stop, time.time() - eta_stop))
        (d / "stop-tentativi.txt").write_text(tentativi, encoding="utf-8") if tentativi else None
        if p211 == "OPEN":
            (d / "revisione-pr211.sh").write_text(f"exit {rev211}\n", encoding="utf-8")
        if aperte:
            (d / "allinea-tutto.sh").write_text("exit 0\n", encoding="utf-8")
            (d / "fila.txt").write_text("a\n", encoding="utf-8")
        if allinea_stato is not None:
            (d / "allinea-tutto-stato.txt").write_text(allinea_stato, encoding="utf-8")
        if pr_stato is not None:
            (d / "allinea-pr-stato.txt").write_text(pr_stato, encoding="utf-8")
        if rami:
            (radice / "tools").mkdir()
            (radice / "tools" / "rami_locali_pubblica.sh").write_text("echo rami\n", encoding="utf-8")
        for comando in ("osascript", "pgrep"):
            a.finto(comando, "exit 1" if comando == "pgrep" and not casa else "")
        a.finto("stat", '/usr/bin/stat -c %Y "$3" 2>/dev/null || /usr/bin/stat -f %m "$3"')
        a.finto("gh", 'case "$1 $2" in "auth status") exit $GH_AUTH;; "pr view") echo "$GH_P211";; "pr list") echo "$GH_APERTE";; esac')
        a.reale("date", "sed", "cut", "tail", "head", "cat", "grep", "cp", "rm", "mkdir", "rmdir")
        lock_dir = a.dir / "lock"
        if lock:
            lock_dir.mkdir()
        env = {"UNIONI_LOCK": str(lock_dir), "UNIONI_PREFISSO": "", "GH_AUTH": str(gh_auth), "GH_P211": p211, "GH_APERTE": str(aperte), **(extra or {})}
        esito = a.lancia(a.copia("tools/unioni_automatiche.sh"), extra=env)
        log = d / "unioni-automatiche.log"
        return esito, log.read_text(encoding="utf-8") if log.exists() else "", d

    def test_giro_completo_senza_nulla_da_fare(self):
        a = Ambiente(self)
        esito, log, _ = self._giro(a)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("lancio rami_locali_pubblica.sh", log)
        self.assertIn("giro finito", log)

    def test_senza_script_dei_rami_locali(self):
        a = Ambiente(self)
        _, log, _ = self._giro(a, rami=False)
        self.assertNotIn("rami_locali_pubblica", log)

    def test_stop_giovane_ferma_tutto(self):
        a = Ambiente(self)
        esito, log, d = self._giro(a, stop="motivo\n", eta_stop=10)
        self.assertIn("fermo: c'è", log)
        self.assertIn("FERMO: motivo", (d / "unioni-stato.txt").read_text(encoding="utf-8"))

    def test_stop_vecchio_si_toglie_e_si_riprova(self):
        a = Ambiente(self)
        _, log, d = self._giro(a, stop="motivo\n", eta_stop=4000, tentativi="1")
        self.assertIn("tentativo 2 di 3", log)
        self.assertFalse((d / "STOP-UNIONI.txt").exists())
        b = Ambiente(self)
        _, log, _ = self._giro(b, stop="motivo\n", eta_stop=4000, tentativi="3")
        self.assertIn("fermo: c'è", log)

    def test_gia_in_corso_land_occupato_casa_e_gh(self):
        for opzioni, atteso in (({"lock": True}, "già in corso"), ({"land": "OCCUPATO:x"}, "land occupato"),
                                ({"casa": True}, "la casa sta lavorando"), ({"gh_auth": 1}, "gh non collegato")):
            a = Ambiente(self)
            _, log, _ = self._giro(a, **opzioni)
            self.assertIn(atteso, log)
            self.assertNotIn("giro finito", log)

    def test_pr_211_unita_o_ferma(self):
        a = Ambiente(self)
        _, log, _ = self._giro(a, p211="OPEN")
        self.assertIn("lancio revisione-pr211.sh", log)
        self.assertIn("giro finito", log)
        b = Ambiente(self)
        esito, log, d = self._giro(b, p211="OPEN", rev211=1)
        self.assertEqual(esito.returncode, 1)
        self.assertIn("FERMO: revisione-pr211.sh fermo", log)
        self.assertTrue((d / "STOP-UNIONI.txt").exists())

    def test_pr_della_casa(self):
        casi = ((None, None, "giro finito"), ("casa ancora al lavoro\n", None, "la casa sta lavorando, riprovo dopo"),
                (None, "x FERMO\n", "FERMO: allinea-pr"), (None, "x FINITO\n", "giro finito"), ("FERMO sonar\n", None, "FERMO: allinea-tutto"))
        for allinea, pr_stato, atteso in casi:
            a = Ambiente(self)
            _, log, _ = self._giro(a, aperte=2, allinea_stato=allinea, pr_stato=pr_stato)
            self.assertIn("lancio allinea-tutto.sh (2 PR aperte)", log)
            self.assertIn(atteso, log)


class TestImportProject(unittest.TestCase):
    def _a(self):
        a = Ambiente(self)
        script = a.copia("scripts/import_project.sh")
        casa = script.parent.parent
        (casa / "tools").mkdir()
        (casa / "tools" / "project_config.py").write_text('print("config ok")\n', encoding="utf-8")
        (a.home / "Desktop").mkdir()
        a.reale("git", "tar", "dirname", "basename", "date", "tr", "grep", "sed", "touch", "cat", "bash", "mkdir", "rm", "id", "python3", "head", "uname")
        a.finto("gh", 'case "$1 $2" in "auth status") exit ${GH_AUTH:-0};; "api user") [ -n "$GH_OWNER" ] && echo "$GH_OWNER" || exit 1;; esac')
        progetto = a.dir / "miolavoro"
        progetto.mkdir()
        (progetto / "file.txt").write_text("x\n", encoding="utf-8")
        return a, script, progetto

    def _lancia(self, a, script, *args, extra=None, solo_bin=False):
        env = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t", **(extra or {})}
        if solo_bin:
            env["PATH"] = str(a.bin)
            return subprocess.run([str(a.bin / "bash"), str(script), *args], env={**env, "HOME": str(a.home)}, capture_output=True, text=True, check=False)
        return a.lancia(script, *args, extra=env)

    def test_errori_di_uso_e_di_nome(self):
        a, script, progetto = self._a()
        self.assertEqual(self._lancia(a, script).returncode, 1)
        self.assertIn("Uso:", self._lancia(a, script, "a", "b", "c").stderr)
        self.assertIn("non è una cartella", self._lancia(a, script, str(a.dir / "no")).stderr)
        self.assertIn("nome repository non valido", self._lancia(a, script, "--no-github", str(progetto), "!!!").stderr)
        self.assertIn("non può essere la Ai-Software-House", self._lancia(a, script, "--no-github", str(script.parent.parent)).stderr)

    def test_senza_git_senza_gh_o_gh_non_loggato(self):
        a, script, progetto = self._a()
        (a.bin / "git").unlink()
        self.assertIn("git non trovato", self._lancia(a, script, str(progetto), solo_bin=True).stderr)
        b, script, progetto = self._a()
        (b.bin / "gh").unlink()
        self.assertIn("gh (GitHub CLI) non trovato", self._lancia(b, script, str(progetto), solo_bin=True).stderr)
        c, script, progetto = self._a()
        self.assertIn("gh non è loggato", self._lancia(c, script, str(progetto), extra={"GH_AUTH": "1"}).stderr)

    def test_senza_github_prima_e_seconda_volta(self):
        a, script, progetto = self._a()
        esito = self._lancia(a, script, "--no-github", str(progetto))
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("git init", esito.stdout)
        self.assertIn("--no-github: salto", esito.stdout)
        self.assertTrue((progetto / ".gitignore").read_text(encoding="utf-8").startswith(".env"))
        esito = self._lancia(a, script, "--no-github", str(progetto))
        self.assertIn("già un repository git", esito.stdout)
        self.assertIn("Niente da committare", esito.stdout)

    def test_file_riservati_gia_tracciati_si_tolgono_dall_indice(self):
        a, script, progetto = self._a()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=progetto, check=True)
        riservato = progetto / ".env"
        riservato.write_text("SEGRETO=1\n", encoding="utf-8")
        try:
            riservato.read_text(encoding="utf-8")
        except PermissionError:
            # K46 (L70): nel recinto i file .env non si leggono (e git non li aggiunge): si prova con un
            # altro file che lo script toglie dall'indice; il caso .env lo prova la copia pubblica.
            riservato.unlink()
            riservato = progetto / "dati.sqlite"
            riservato.write_text("DATI\n", encoding="utf-8")
        subprocess.run(["git", "add", "-f", riservato.name, "file.txt"], cwd=progetto, check=True)
        esito = self._lancia(a, script, "--no-github", str(progetto))
        self.assertIn("già tracciati", esito.stdout)
        tracciati = subprocess.run(["git", "ls-files"], cwd=progetto, capture_output=True, text=True, check=True).stdout
        self.assertNotIn(riservato.name, tracciati)

    def test_con_github_crea_il_repository_o_fa_solo_push(self):
        a, script, progetto = self._a()
        esito = self._lancia(a, script, str(progetto), "Nome Repo", extra={"GH_OWNER": "io"})
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Creo il repository privato 'Nome-Repo'", esito.stdout)
        self.assertIn("repo create Nome-Repo --private", a.registro())
        b, script, progetto = self._a()
        remoto = b.dir / "remoto.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=progetto, check=True)
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/io/remoto.git"], cwd=progetto, check=True)
        globale = b.dir / "gitconfig"  # git manda in una cartella quello che crede di spingere su GitHub
        globale.write_text(f'[url "{remoto}"]\n\tinsteadOf = https://github.com/io/remoto.git\n', encoding="utf-8")
        esito = self._lancia(b, script, str(progetto), extra={"GIT_CONFIG_GLOBAL": str(globale)})
        self.assertIn("faccio solo push", esito.stdout, esito.stderr)
        self.assertEqual(esito.returncode, 0, esito.stderr)


class TestOfficeService(unittest.TestCase):
    def _a(self):
        a = Ambiente(self)
        script = a.copia("tools/office_service.sh")
        a.finto("launchctl", 'if [ "$1" = print ]; then echo "   runs = 3"; echo "   last exit code = 0"; echo "   altro = 1"; fi')
        a.reale("mkdir", "rm", "cat", "id", "grep", "sed", "python3", "dirname")
        return a, script

    def test_installa_con_e_senza_progetto_e_disinstalla(self):
        a, script = self._a()
        esito = a.lancia(script, "install")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        plist = a.home / "Library" / "LaunchAgents" / "com.ai-software-house.office.plist"
        self.assertNotIn("--project", plist.read_text(encoding="utf-8"))
        self.assertIn("Ufficio attivo", esito.stdout)
        a.lancia(script, "install", "--project", "demo")
        self.assertIn("<string>--project</string><string>demo</string>", plist.read_text(encoding="utf-8"))
        esito = a.lancia(script, "uninstall")
        self.assertIn("Ufficio disattivato.", esito.stdout)
        self.assertFalse(plist.exists())

    def test_stato_acceso_e_spento(self):
        a, script = self._a()
        a.finto("curl", 'echo \'[{"status": "in corso"}, {"status": "finita"}]\'')
        esito = a.lancia(script, "status")
        self.assertIn("Ufficio acceso", esito.stdout)
        self.assertIn("sessioni: 2 (attive: 1)", esito.stdout)
        self.assertIn("servizio:", esito.stdout)
        b, script = self._a()
        b.finto("curl", "exit 7")
        esito = b.lancia(script, "status")
        self.assertIn("Ufficio spento", esito.stdout)

    def test_uso_sbagliato(self):
        a, script = self._a()
        esito = a.lancia(script, "boh")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("Uso:", esito.stdout)


if __name__ == "__main__":
    unittest.main()
