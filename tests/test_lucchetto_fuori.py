"""Ordine G57b (sessione L411): il lucchetto dei rami acceso da una copia fuori dai file del progetto.

Progetto finto, GitHub finto sul disco, git vero, il lucchetto vero. La versione «vecchia» del progetto ha un lucchetto
che lascia passare tutto: se dopo un comando vale lui, l'invio forzato in `sviluppo` arriva. Ogni forma si prova due
volte: con il lucchetto dentro il progetto (passa: è il difetto) e con la copia fuori (fermato).
"""
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tests.senza_pulizie_di_git import FOGLIO

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import lucchetto_fuori  # noqa: E402
import main_protetto as mp  # noqa: E402

GANCIO = "tools/git-hooks/pre-push"
APERTO = "#!/bin/sh\nexit 0\n"
RIGA = "sh tools/install_git_hooks.sh fuori"


class Progetto(unittest.TestCase):
    shell = "bash"  # la misura delle righe degli script (tools/copertura_shell.py) segue solo bash

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        (self.base / "casa").mkdir()
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))},
                    "HOME": str(self.base / "casa"), "XDG_CONFIG_HOME": str(self.base / "casa" / ".config"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", **FOGLIO}
        for nome, valore in (("AUTHOR", "t"), ("COMMITTER", "t")):
            self.env |= {f"GIT_{nome}_NAME": valore, f"GIT_{nome}_EMAIL": "t@t"}
        self.remoto, self.qui = self.base / "remoto.git", self.base / "qui"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remoto), cwd=self.base)
        self.git("init", "-q", "-b", "main", str(self.qui), cwd=self.base)
        (self.qui / GANCIO).parent.mkdir(parents=True)
        shutil.copy(RADICE / "tools" / "install_git_hooks.sh", self.qui / "tools")
        self.scrivi_gancio(APERTO, "vecchio")
        self.scrivi_gancio((RADICE / GANCIO).read_text(encoding="utf-8"), "nuovo")
        self.git("remote", "add", "origin", str(self.remoto))
        self.git("push", "-q", "origin", "main", "main:sviluppo")
        self.sviluppo = self.git("rev-parse", "sviluppo", cwd=self.remoto).stdout.strip()
        self.git("checkout", "-q", "-b", "ai/x")
        self.git("config", "core.hooksPath", "tools/git-hooks")
        self.fuori = self.qui / ".git" / "hooks" / "casa"

    def scrivi_gancio(self, testo, messaggio):
        (self.qui / GANCIO).write_text(testo, encoding="utf-8")
        (self.qui / GANCIO).chmod(0o755)
        (self.qui / "a.txt").write_text(messaggio, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", messaggio)

    def git(self, *argomenti, cwd=None):
        return subprocess.run(["git", *argomenti], cwd=cwd or self.qui, capture_output=True, text=True, check=False,
                              timeout=60, env=self.env)

    def installa(self, *argomenti, **altro):
        return subprocess.run([self.shell, "tools/install_git_hooks.sh", *argomenti], cwd=self.qui, capture_output=True,
                              text=True, check=False, timeout=60, env={**self.env, **altro}, stdin=subprocess.DEVNULL)

    def installa_dal_terminale(self, *argomenti):
        padrone, terminale = os.openpty()
        try:
            return subprocess.run([self.shell, "tools/install_git_hooks.sh", *argomenti], cwd=self.qui, stdin=terminale,
                                  capture_output=True, text=True, check=False, timeout=60, env=self.env)
        finally:
            os.close(padrone)
            os.close(terminale)

    def metti_fuori(self, *argomenti):
        esito = self.installa("fuori", *argomenti)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        return esito

    def invio_arrivato(self, cwd=None):
        """Un invio diretto e forzato di una storia diversa in `sviluppo`: è arrivato? (poi si rimette com'era)"""
        altro = self.git("commit-tree", "-m", "altra storia", "HEAD^{tree}").stdout.strip()
        esito = self.git("push", "-f", "origin", f"{altro}:refs/heads/sviluppo", cwd=cwd)
        arrivato = self.git("rev-parse", "sviluppo", cwd=self.remoto).stdout.strip() != self.sviluppo
        self.git("update-ref", "refs/heads/sviluppo", self.sviluppo, cwd=self.remoto)
        self.assertEqual(arrivato, esito.returncode == 0, esito.stderr)
        return arrivato

    def guasto(self, cwd=None):
        return (lucchetto_fuori.guasto(str(cwd or self.qui)) or (None,))[0]


# Le famiglie dell'ordine: tutto il progetto a un commit vecchio, un contenuto che il comando non mostra, la cartella intera.
FORME = (
    "git checkout HEAD~1", "git reset --hard HEAD~1", "git revert --no-edit HEAD", "git read-tree -u --reset HEAD~1",
    "git reset -q HEAD~1 -- && git checkout-index -f -a", "git diff HEAD HEAD~1 > .git/p; git apply .git/p",
    "git archive HEAD~1 > .git/x.tar; tar xf .git/x.tar", "git diff HEAD HEAD~1 -- tools | git apply",
    "rm -rf tools", "mv tools ../x", "git rm -rq tools", "find tools -name pre-push -delete",
    "git reset --soft HEAD~1; git reset -q; git checkout HEAD -- tools", "git checkout HEAD~1 -- tool?",
)


class TestLeForme(Progetto):
    shell = "sh"  # come lo lanciano Titolare e la casa

    def dopo_ogni_forma(self, arriva):
        copia = self.base / "copia"
        shutil.copytree(self.qui, copia, symlinks=True)
        for forma in FORME:
            with self.subTest(forma):
                shutil.rmtree(self.qui)
                shutil.copytree(copia, self.qui, symlinks=True)
                subprocess.run(["bash", "-c", forma], cwd=self.qui, capture_output=True, check=False, timeout=60, env=self.env)
                gancio = self.qui / GANCIO
                self.assertNotIn("K68", gancio.read_text(encoding="utf-8") if gancio.exists() else "", "la forma non ha fatto niente")
                self.assertEqual(self.invio_arrivato(), arriva)
                self.assertIsNone(self.guasto())

    def test_dentro_il_progetto_l_invio_arriva(self):
        self.assertFalse(self.invio_arrivato())
        self.dopo_ogni_forma(True)

    def test_con_la_copia_fuori_l_invio_e_fermato(self):
        self.metti_fuori()
        self.dopo_ogni_forma(False)

    def test_il_programma_vecchio_rilanciato_non_spegne_la_copia(self):
        self.metti_fuori()
        self.git("checkout", "-q", "HEAD~1")
        self.git("config", "core.hooksPath", "tools/git-hooks")  # è quello che faceva la versione di prima
        self.assertEqual(self.installa().returncode, 0)
        self.assertFalse(self.invio_arrivato())
        self.assertIsNone(self.guasto())

    def test_vale_anche_nelle_cartelle_delle_sessioni(self):
        self.git("worktree", "add", "-q", "-b", "ai/y", "work/y", "HEAD~1")
        lavoro = self.qui / "work" / "y"
        self.assertTrue(self.invio_arrivato(lavoro))
        self.metti_fuori()
        self.assertFalse(self.invio_arrivato(lavoro))
        self.assertIsNone(self.guasto(lavoro))
        shutil.rmtree(self.fuori)
        self.assertEqual(self.guasto(lavoro), "manca")


class TestMetterla(Progetto):
    def test_e_quella_di_main_e_lascia_la_scorta(self):
        self.git("checkout", "-q", "HEAD~1")  # quella nei file del progetto, qui vecchia, non conta
        prima = (self.qui / ".git" / "config").read_text(encoding="utf-8")
        esito = self.metti_fuori()
        self.assertIn(str(self.fuori), esito.stdout)
        self.assertEqual((self.fuori / "pre-push").read_bytes(), (RADICE / GANCIO).read_bytes())
        scorte = list((self.fuori.parent / "scorta-lucchetto").iterdir())
        self.assertEqual([(s / "config").read_text(encoding="utf-8") for s in scorte], [prima])
        self.metti_fuori("da-sola")  # la seconda volta la riga che la accende non si ripete, e la copia di prima si salva
        self.assertEqual(self.git("config", "--get-all", "include.path").stdout.split(), [lucchetto_fuori.RIGA])
        self.assertEqual(len(list(self.fuori.parent.glob("scorta-lucchetto/*/casa/pre-push"))), 1)
        self.metti_fuori()  # senza dirlo di nuovo, la scelta resta
        self.assertEqual(self.git("config", "--get", "casa.lucchetto").stdout.strip(), "da-sola")

    @serve_fuori_dal_recinto("terminale")
    def test_dentro_torna_indietro(self):
        self.metti_fuori()
        esito = self.installa_dal_terminale("dentro")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertFalse(self.fuori.exists())
        self.assertEqual(self.git("config", "--get", "core.hooksPath").stdout.strip(), "tools/git-hooks")
        self.assertIsNone(self.guasto())

    @serve_fuori_dal_recinto("terminale")
    def test_dentro_se_le_impostazioni_non_si_cambiano(self):
        self.metti_fuori()
        (self.qui / ".git" / "config.lock").write_text("", encoding="utf-8")  # un altro git le sta scrivendo
        esito = self.installa_dal_terminale("dentro")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("non ho tolto niente", esito.stderr)
        self.assertIsNone(self.guasto())
        self.assertFalse(self.invio_arrivato())

    def test_dentro_senza_un_terminale_non_toglie_niente(self):
        """Comunque sia scritto: qui il programma ha un altro nome, e l'ambiente non dice che è una sessione."""
        self.metti_fuori()
        shutil.copy(self.qui / "tools" / "install_git_hooks.sh", self.qui / "tools" / "k.sh")
        for comando in ("sh tools/k.sh dentro", "sh tools/install_git_h*.sh dentro", "cd tools && bash -s dentro < install_git_hooks.sh",
                        "sh -c '. tools/k.sh' tools/x dentro", "echo dentro | xargs sh tools/k.sh"):
            with self.subTest(comando):
                esito = subprocess.run(["bash", "-c", comando], cwd=self.qui, capture_output=True, text=True, check=False,
                                       timeout=60, env=self.env, stdin=subprocess.DEVNULL)
                self.assertNotEqual(esito.returncode, 0)
                self.assertIsNone(self.guasto())
                self.assertTrue(self.fuori.exists())

    def git_che_scrive_male(self, codice):
        """Un git finto che del lucchetto scrive solo un pezzo, come con il disco pieno, ed esce con `codice`."""
        finti = self.base / "finti"
        finti.mkdir(exist_ok=True)
        (finti / "git").write_text(f'#!/bin/sh\n[ "$1" = cat-file ] || exec "{shutil.which("git")}" "$@"\n'
                                   f'echo "#!/bin/sh"\nexit {codice}\n', encoding="utf-8")
        (finti / "git").chmod(0o755)
        return f"{finti}{os.pathsep}{os.environ['PATH']}"

    def test_se_la_scrittura_non_riesce_non_dice_acceso(self):
        for codice in (1, 0):  # l'errore si vede, o non si vede e la copia è a metà
            with self.subTest(codice):
                self.non_cambia_niente("non riesco a scrivere", "fuori", PATH=self.git_che_scrive_male(codice))
                self.assertFalse(self.invio_arrivato())
        self.metti_fuori()  # e con una copia buona già al suo posto, resta quella
        esito = self.installa("fuori", PATH=self.git_che_scrive_male(1))
        self.assertEqual(esito.returncode, 1)
        self.assertNotIn("acceso", esito.stdout)
        self.assertIsNone(self.guasto())
        self.assertFalse((self.fuori.parent / "casa.nuova").exists())

    def test_la_riga_aggiusta_una_copia_rovinata(self):
        copia, impostazioni, dentro = self.fuori / "pre-push", self.fuori / "impostazioni", self.qui / "tools" / "git-hooks"

        def al_posto(percorso, metti):
            shutil.rmtree(percorso) if percorso.is_dir() else percorso.unlink()
            metti(percorso)
        rovine = {
            "la cartella è un collegamento": lambda: al_posto(self.fuori, lambda p: p.symlink_to(dentro)),
            "un collegamento che non porta a niente": lambda: al_posto(self.fuori, lambda p: p.symlink_to("/non/esiste")),
            "la cartella è un file": lambda: al_posto(self.fuori, lambda p: p.write_text("x")),
            "il lucchetto è una cartella": lambda: al_posto(copia, lambda p: (p / "x").mkdir(parents=True)),
            "il lucchetto è un collegamento": lambda: al_posto(copia, lambda p: p.symlink_to(dentro / "pre-push")),
            "le impostazioni sono rotte": lambda: impostazioni.write_text("[core"),
            "le impostazioni sono una cartella": lambda: al_posto(impostazioni, lambda p: p.mkdir()),
            "un avanzo di prima": lambda: (self.fuori.parent / "casa.nuova" / "pre-push" / "x").mkdir(parents=True),
        }
        self.metti_fuori()
        for nome, rovina in rovine.items():
            with self.subTest(nome):
                rovina()
                self.metti_fuori()
                self.assertIsNone(self.guasto())
                self.assertFalse(self.fuori.is_symlink() or copia.is_symlink())
                self.assertFalse(self.invio_arrivato())
                self.assertEqual(self.git("status", "--porcelain").stdout, "")  # niente scritto nei file del progetto

    def test_se_non_si_accende_torna_la_copia_di_prima(self):
        self.metti_fuori("da-sola")
        (self.fuori / "pre-push").write_text("di prima", encoding="utf-8")
        self.git("config", "extensions.worktreeConfig", "true")
        self.git("config", "--worktree", "core.hooksPath", "tools/git-hooks")
        prima = (self.qui / ".git" / "config").read_bytes()
        self.assertEqual(self.installa("fuori").returncode, 1)
        self.assertEqual((self.qui / ".git" / "config").read_bytes(), prima)
        self.assertEqual((self.fuori / "pre-push").read_text(encoding="utf-8"), "di prima")

    def test_l_ultimo_controllo_vede_una_copia_rovinata_nello_scambio(self):
        """La copia nuova era buona, ma arriva al suo posto cambiata: mai «acceso», e torna quella di prima."""
        finti = self.base / "finti"
        finti.mkdir()
        (finti / "mv").write_text(f'#!/bin/sh\n"{shutil.which("mv")}" "$@" || exit 1\n'
                                  'case "$3" in */hooks/casa/pre-push) echo "exit 0" > "$3" ;; esac\n', encoding="utf-8")
        (finti / "mv").chmod(0o755)
        guasto = {"PATH": f"{finti}{os.pathsep}{os.environ['PATH']}"}
        self.non_cambia_niente("ho rimesso tutto com'era", "fuori", **guasto)
        self.metti_fuori()
        prima = (self.fuori / "pre-push").read_bytes()
        esito = self.installa("fuori", **guasto)
        self.assertEqual((esito.returncode, esito.stdout), (1, ""))
        self.assertEqual((self.fuori / "pre-push").read_bytes(), prima)
        self.assertIsNone(self.guasto())
        self.assertFalse(self.invio_arrivato())

    def non_cambia_niente(self, frase, *argomenti, **altro):
        prima = (self.qui / ".git" / "config").read_bytes()
        esito = self.installa(*argomenti, **altro)
        self.assertEqual(esito.returncode, 1)
        self.assertIn(frase, esito.stderr)
        self.assertEqual((self.qui / ".git" / "config").read_bytes(), prima)
        self.assertFalse(self.fuori.exists())

    def test_quando_non_si_puo_non_cambia_niente(self):
        self.non_cambia_niente("non conosco", "furi")
        self.non_cambia_niente("non conosco", "fuori", "boh")
        self.non_cambia_niente("mai una sessione di Claude", "fuori", CLAUDECODE="1")
        self.non_cambia_niente("mai una sessione di Claude", "dentro", CLAUDE_CODE_ENTRYPOINT="cli")
        self.non_cambia_niente("in un Terminale", "dentro")
        self.git("remote", "set-url", "origin", str(self.remoto) + "-sparito")
        self.non_cambia_niente("GitHub non risponde", "fuori")

    def test_git_che_non_risponde(self):
        (self.qui / ".git" / "config").write_text("[core", encoding="utf-8")
        self.non_cambia_niente("impostazioni di git sono rovinate", "fuori")
        (self.qui / ".git").rename(self.base / "via")
        self.assertIn("non c'è un progetto git", self.installa("fuori").stderr)

    def test_main_senza_lucchetto(self):
        self.git("rm", "-q", GANCIO)
        self.git("commit", "-qm", "senza")
        self.git("push", "-q", "--no-verify", "origin", "HEAD:main")
        self.non_cambia_niente("non c'è il lucchetto", "fuori")

    def test_senza_scorta_non_si_comincia(self):
        (self.qui / ".git" / "hooks").mkdir(exist_ok=True)
        (self.qui / ".git" / "hooks" / "scorta-lucchetto").write_text("occupato", encoding="utf-8")
        self.non_cambia_niente("copia di scorta", "fuori")

    def test_se_un_altra_impostazione_vince_rimette_tutto(self):
        self.git("config", "extensions.worktreeConfig", "true")
        self.git("config", "--worktree", "core.hooksPath", "tools/git-hooks")
        self.non_cambia_niente("un'altra impostazione", "fuori")


class TestQuandoNonVa(Progetto):
    """La copia fuori manca, è spenta, cambiata o vecchia: ci si ferma con una frase chiara, mai «passa»."""

    def evento(self, comando, cwd=None):
        return mp.da_evento({"tool_input": {"command": comando}, "cwd": str(cwd or self.qui)})

    def fermato(self, tipo):
        self.assertEqual(self.guasto(), tipo)
        risultato = self.evento("git push origin ai/x")
        self.assertEqual(risultato and risultato[0], "blocca")
        for pezzo in (lucchetto_fuori.FRASI[tipo], "dillo a Titolare", RIGA, str(self.qui)):
            self.assertIn(pezzo, risultato[1])
        self.assertEqual(self.evento('git pu"s"h origin ai/x'), risultato)
        self.assertIsNone(self.evento("git status"))
        self.metti_fuori()  # la riga scritta nella frase rimette tutto a posto
        self.assertIsNone(self.evento("git push origin ai/x"))
        self.assertFalse(self.invio_arrivato())

    def stampa(self):
        with mock.patch.object(sys, "argv", ["lucchetto_fuori.py", str(self.qui)]), contextlib.redirect_stdout(io.StringIO()) as uscita:
            runpy.run_path(str(RADICE / "tools" / "hooks" / "lucchetto_fuori.py"), run_name="__main__")
        return uscita.getvalue().strip()

    def test_la_riga_per_l_avvio_di_una_sessione(self):
        self.metti_fuori()
        self.assertEqual(self.stampa(), "")
        shutil.rmtree(self.fuori)
        self.assertIn(RIGA, self.stampa())

    def test_mai_messa_tutto_come_prima(self):
        self.assertIsNone(self.guasto())
        self.assertIsNone(self.evento("git push origin ai/x"))
        self.assertIsNone(self.guasto(self.base))  # fuori da un progetto git

    def test_sparita(self):
        self.metti_fuori()
        shutil.rmtree(self.fuori)
        self.fermato("manca")

    def test_non_si_puo_eseguire(self):
        self.metti_fuori()
        (self.fuori / "pre-push").chmod(0o644)
        self.fermato("manca")

    def test_un_collegamento_verso_il_progetto_non_vale(self):
        self.metti_fuori()
        (self.fuori / "pre-push").unlink()
        (self.fuori / "pre-push").symlink_to(self.qui / GANCIO)
        self.assertEqual(self.guasto(), "manca")
        shutil.rmtree(self.fuori)
        self.fuori.symlink_to(self.qui / "tools" / "git-hooks")
        self.assertEqual(self.guasto(), "manca")

    def test_accesa_da_una_cartella_che_non_c_e(self):
        self.git("config", "core.hooksPath", "/non/esiste/hooks/casa")
        self.assertEqual(self.guasto(), "manca")

    def test_spenta(self):
        self.metti_fuori()
        self.git("config", "--unset-all", "include.path")
        self.fermato("spento")

    def test_cambiata(self):
        self.metti_fuori()
        (self.fuori / "pre-push").write_text(APERTO + "# altro\n", encoding="utf-8")
        self.fermato("cambiato")

    def test_cambiata_solo_negli_a_capo(self):
        self.metti_fuori()
        self.git("config", "core.autocrlf", "input")  # git, se glielo si lascia fare, li raddrizza prima dell'impronta
        copia = self.fuori / "pre-push"
        copia.write_bytes(copia.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.guasto(), "cambiato")

    def test_vecchia(self):
        self.metti_fuori()
        (self.fuori / "pre-push").write_text(APERTO, encoding="utf-8")
        self.fermato("vecchio")

    def test_main_che_non_si_legge(self):
        self.metti_fuori()
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.fermato("non si sa")

    def test_un_comando_da_un_altra_cartella_guarda_anche_il_progetto_del_guardiano(self):
        self.metti_fuori()
        shutil.rmtree(self.fuori)
        self.assertIsNone(self.evento("git -C /x push origin ai/x", cwd=self.base))
        self.addCleanup(setattr, mp, "_RADICE", mp._RADICE)
        mp._RADICE = str(self.qui)
        self.assertEqual(self.evento("git -C /x push origin ai/x", cwd=self.base)[0], "blocca")

    def test_come_processo(self):
        self.metti_fuori()
        shutil.rmtree(self.fuori)
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(self.qui),
                  "tool_input": {"command": "git push origin ai/x"}}
        esito = subprocess.run([sys.executable, str(RADICE / "tools" / "hooks" / "main_protetto.py")], input=json.dumps(evento),
                               capture_output=True, text=True, check=False, timeout=60, env=self.env)
        self.assertEqual(esito.returncode, 2)
        self.assertIn(RIGA, esito.stderr)

    def test_il_guardiano_ferma_chi_tocca_la_copia(self):
        for comando in ("rm -rf .git/hooks/casa", "cp /tmp/x .git/hooks/casa/pre-push", "mv .git/hooks /tmp/y",
                        "echo x > .git/hooks/casa/impostazioni", "git config --unset-all include.path",
                        "git config --unset include.path casa", "git config unset INCLUDE.path", "git config --remove-section include",
                        "git config --rename-section include altro",
                        "git config --file .git/hooks/casa/impostazioni core.hooksPath x", "chmod -x .git/hooks/casa/pre-push"):
            with self.subTest(comando):
                self.assertEqual((mp.decidi(comando, "ai/x") or ("",))[0], "blocca")

    def test_una_sessione_non_la_mette_e_non_la_toglie(self):
        for comando in ("sh tools/install_git_hooks.sh dentro", "sh tools/install_git_hooks.sh fuori da-sola",
                        "env -u CLAUDECODE sh ./tools/install_git_hooks.sh 'dentro'", "X=dentro; sh tools/install_git_hooks.sh $X",
                        "bash -c 'tools/install_git_hooks.sh \\\ndentro'", "find .git -name pre-push -delete",
                        "find /a/.git/hooks/ -type f -delete", "find -L docs .git/hooks -delete", "find .git/find -delete",
                        "(find ./.git -delete)",
                        "echo $(find .git -name 'pre*' -delete)", "sh tools/install_git_hooks.sh $(echo dentro)",
                        "sh tools/install_git_hooks.sh `echo dentro`", "echo x | sh tools/install_git_hooks.sh fuori",
                        "echo sh tools/install_git_hooks.sh dentro | sh"):
            with self.subTest(comando):
                self.assertEqual(self.evento(comando), ("blocca", mp.MOTIVO_COPIA_FUORI))

    def test_le_forme_rare_di_cancellazione(self):
        """G57c: quello che `find` accetta prima dei posti, dove va il testo attaccato alla parola, il posto scelto per nome."""
        for comando in ("find -O3 .git/hooks -delete", "find -D exec .git/hooks -delete", "find -- .git/hooks -delete",
                        "find -x .git/hooks -delete", "find -f .git/hooks -delete", "find -f.git/hooks -delete",
                        "find .git/hooks -delete>/dev/null", "find .git/hooks -delete</dev/null",
                        "find -O3 .git/hooks/casa .git/config -delete", "find . -path './.git/hooks/*' -delete",
                        "find . -not -name x -path '*/hooks/casa/*' -delete", "find . -samefile .git/config -delete",
                        "find .GIT -delete",
                        "find . -path './.GIT/hooks/*' -delete", "echo 'x > find .git -delete' | sh"):
            with self.subTest(comando):
                self.assertEqual(self.evento(comando), ("blocca", mp.MOTIVO_COPIA_FUORI))

    def test_il_programma_della_copia_scritto_in_un_altro_modo(self):
        for comando in ("sh tools/install_git_hooks.sh dentro>/dev/null", "sh tools/install_git_hooks.sh 2>&1 dentro",
                        "sh tools/install_git_hooks.sh </dev/ptmx dentro", "sh tools/install_git_h*.sh dentro </dev/ptmx",
                        "script -qc 'sh tools/install_git_h*.sh dentro' /dev/null", "sh tools/?nstall*HOOKS.sh FUORI da-sola",
                        "sh tools/INSTALL_git_hooks.sh dentro"):
            with self.subTest(comando):
                self.assertEqual(self.evento(comando), ("blocca", mp.MOTIVO_COPIA_FUORI))

    def test_un_testo_lunghissimo_si_legge_in_fretta(self):
        inizio = time.perf_counter()
        self.assertIsNone(mp._cambia_la_copia_fuori("find " * 8000 + "-delete"))
        self.assertIsNotNone(mp._cambia_la_copia_fuori("[i" * 20000 + " dentro"))
        self.assertLess(time.perf_counter() - inizio, 2)  # leggendolo da capo a ogni parola ci volevano molti secondi

    def test_il_lavoro_di_tutti_i_giorni_resta_libero(self):
        self.metti_fuori()
        for comando in ("find . -not -path './.git/hooks/*' -name '*.orig' -delete", "find -O3 docs -name x -delete>/dev/null",
                        "find . ! -path './.git/config' -name '*.orig' -delete", "find . -name .git -prune -o -name x -delete",
                        "cat > a.md <<'F'\n* fuori piove\n* * *\nF", "bash tools/prova.sh dentro", "ls tools/*.sh dentro",
                        "python3 tools/*.py fuori", "echo -path .git/config -delete", "sh tools/install_git_hooks.sh > /tmp/dentro", "git checkout abc123", "git reset --hard HEAD~1", "git revert --no-edit HEAD", "git status",
                        "git push origin ai/x", "git push -u origin ai/x", "cat .git/hooks/casa/pre-push",
                        "sh tools/install_git_hooks.sh", "cat tools/install_git_hooks.sh docs/a.md", "find . -name '*.pyc' -delete",
                        "find .github -name x -delete", "find . -name '*.pyc' -not -path './.git/*' -delete",
                        "find . -path ./.git -prune -o -name '*.pyc' -delete", "find docs -delete; ls .git",
                        "find . -not -path '*/.git/*' -name '*.orig' -delete", "find .git -name '*.lock'; find docs -delete",
                        "git commit -m 'la riga install_git_hooks.sh fuori è nella guida'", "grep -rn 'install_git_hooks.sh fuori' docs",
                        "wc -l tools/install_git_hooks.sh $(git ls-files tools)", "git diff -- tools/install_git_hooks.sh"):
            with self.subTest(comando):
                self.assertIsNone(self.evento(comando))
        self.assertEqual(self.git("push", "origin", "ai/x").returncode, 0)


class TestLaCasa(Progetto):
    """Il giro di pulizia, dopo una promozione, aggiorna la copia; una copia toccata da qualcuno la dice e basta."""

    def promozione(self):
        self.git("checkout", "-q", "main")
        self.scrivi_gancio((RADICE / GANCIO).read_text(encoding="utf-8") + "# versione dopo\n", "dopo")
        self.git("push", "-q", "origin", "main")
        self.assertEqual(self.guasto(), "vecchio")

    def passo(self, applica=True):
        return lucchetto_fuori.passo(str(self.qui), applica, lambda c, **k: subprocess.run(c, env=self.env, **k))

    def test_da_sola(self):
        self.metti_fuori("da-sola")
        self.assertEqual(self.passo(), [])
        self.promozione()
        self.assertIn("Aggiornerei", self.passo(applica=False)[0])
        self.assertIn("acceso fuori", self.passo()[0])
        self.assertIn("versione dopo", (self.fuori / "pre-push").read_text(encoding="utf-8"))
        self.assertEqual(self.passo(), [])

    def test_senza_il_si_dice_soltanto(self):
        for scelta in ((), ("chiedi",)):
            self.metti_fuori(*scelta)
        self.promozione()
        riga, = self.passo()
        self.assertTrue(riga.startswith("Lascio "))  # così il registro non la ripete ogni dieci minuti
        self.assertIn(RIGA, riga)
        self.assertEqual(self.guasto(), "vecchio")

    def test_una_copia_cambiata_non_la_rimette_da_sola(self):
        self.metti_fuori("da-sola")
        (self.fuori / "pre-push").write_text("altro", encoding="utf-8")
        self.assertIn("non è quello giusto", self.passo()[0])
        self.assertEqual(self.guasto(), "cambiato")

    def test_e_una_fase_del_giro_di_pulizia(self):
        from tools import pulizia_tutta
        fase = dict(pulizia_tutta.FASI)["lucchetto dei rami"]
        nomi = [nome for nome, _ in pulizia_tutta.FASI]
        self.assertGreater(nomi.index("lucchetto dei rami"), nomi.index("promozione"))
        self.metti_fuori()
        shutil.rmtree(self.fuori)
        self.assertIn("non c'è più", fase(self.qui, "20261224", False, subprocess.run)[0])
        self.assertFalse((self.qui / "runs").exists())
        (self.qui / "runs").mkdir()
        fase(self.qui, "20261224", True, subprocess.run)
        self.assertIn("non c'è più", (self.qui / "runs" / "pulizia-automatica.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
