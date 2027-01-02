"""Ordine G74g: importando un progetto scritto da altri non parte nessun programma portato dal progetto.

Script, generatore del foglio e git sono veri, in cartelle temporanee. Il programma «portato dal progetto» è innocuo:
scrive il suo nome in un file segno. Se quel file nasce, è partito.
"""
import io
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tests import nel_recinto
from tests.test_import_progetto_storia import FIRMA
from tests.test_import_solo_dentro import GH_COME_IL_VERO, Cartelle, ConLaCasa
from tests.test_shell_prove import RADICE
from tools import project_config as pc
from tools import workspace

SCRIPT = RADICE / "scripts" / "import_project.sh"
DA_PARTE = "le ho messe da parte"
NON_ACCETTO = "c'è una cosa che non accetto"
AGGANCI = ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit", "pre-push", "post-index-change",
           "reference-transaction", "pre-auto-gc", "post-checkout", "post-merge", "post-rewrite", "fsmonitor-watchman")
# Le voci del manuale di git (2.43 e 2.56) che sono un programma o un percorso, più quelle di git-lfs.
VOCI_PERICOLOSE = """
alias.x alias.x.command blame.ignoreRevsFile browser.x.cmd browser.x.path bundle.x.uri commit.template core.alternateRefsCommand
core.askPass core.editor core.fsmonitor core.gitProxy core.hooksPath core.pager core.sshCommand credential.helper
credential.https://x.y.helper diff.external diff.orderFile diff.x.command diff.x.textconv difftool.x.cmd difftool.x.path
fetch.bundleURI fetch.fsck.skipList format.outputDirectory format.signatureFile fsck.skipList gc.recentObjectsHook
gitcvs.dbName gitcvs.logFile gpg.openpgp.program gpg.program gpg.ssh.allowedSignersFile gpg.ssh.defaultKeyCommand
gpg.ssh.program gpg.ssh.revocationFile gui.newBranchTemplate guitool.x.cmd help.browser help.htmlPath hook.x.command
hook.x.event http.cookieFile http.proxy http.proxySSLCAInfo http.proxySSLCert http.proxySSLKey http.sslCAInfo http.sslCAPath
http.sslCert http.sslKey http.https://x.y.proxy imap.tunnel include.path instaweb.browser instaweb.httpd instaweb.modulePath
interactive.diffFilter lfs.customtransfer.x.path lfs.extension.x.clean mailmap.file man.x.cmd man.x.path merge.x.driver
mergetool.x.cmd mergetool.x.path pager.log protocol.ext.allow protocol.allow push.recurseSubmodules receive.fsck.skipList
receive.procReceiveRefs remote.x.mirror remote.x.proxy remote.x.push remote.x.receivepack remote.x.uploadpack remote.x.vcs
sendemail.aliasesFile sendemail.ccCmd sendemail.headerCmd sendemail.sendmailCmd sendemail.smtpSSLCertPath
sendemail.smtpSSLClientCert sendemail.smtpSSLClientKey sendemail.smtpServer sendemail.toCmd sequence.editor submodule.recurse
submodule.x.gitdir submodule.x.update trace2.eventTarget trace2.normalTarget trace2.perfTarget trailer.x.cmd trailer.x.command
uploadpack.packObjectsHook url.x.insteadOf url.x.pushInsteadOf web.browser una.voceDiDomani
""".split()
VOCI_CHE_FERMANO = """
core.attributesFile core.excludesFile filter.x.clean filter.x.process filter.x.required filter.x.smudge
extensions.nuovaDiDomani extensions.refStorage fsmonitor.socketDir gc.repackFilterTo http.saveCookies http.https://x.y.saveCookies
includeIf.gitdir:/.path init.templateDir lfs.storage
""".split()
NORMALE = """[core]
\trepositoryformatversion = 0
\tfilemode = true
\tbare = false
\tlogallrefupdates = true
; un commento di Titolare
[remote "origin"]
\turl = https://github.com/io/progetto.git
\tfetch = +refs/heads/*:refs/remotes/origin/*
[branch "main"]
\tremote = origin
\tmerge = refs/heads/main
\tvscode-merge-base = origin/main
[user]
\tname = Io
[pull]
\trebase = true
"""


class ConUnProgrammaDentro(ConLaCasa):
    """Un progetto con un salvataggio e un programma innocuo, che lascia un segno se parte."""

    def setUp(self):
        super().setUp()
        self.segno = self.dir / "SEGNO"
        self.rifai()

    def rifai(self) -> None:
        self.progetto = self.nuovo()
        self.programma = self.progetto / "male.sh"
        self.scrivi_programma(self.programma)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        (self.progetto / "nuovo.txt").write_text("da salvare\n", encoding="utf-8")
        self.segno.unlink(missing_ok=True)

    def scrivi_programma(self, file: Path) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f'#!/bin/sh\necho "$0 $*" >> "{self.segno}"\nexit 0\n', encoding="utf-8")
        file.chmod(0o755)

    def voce(self, nome: str, valore: str) -> None:
        self.git("config", "-f", ".git/config", "--add", nome, valore)

    def importa(self, *opzioni: str, **ambiente: str) -> subprocess.CompletedProcess:
        # S22c: nel recinto della casa il git e il python3 di Apple hanno bisogno di una provvisoria dove scrivere (xcrun_db),
        # se no si lamentano in cima al messaggio. HOME la dà già `lancia`. Nella stanza di Claude non basta: S22d.
        extra = {**FIRMA, "TMPDIR": str(self.a.dir), **ambiente}
        return self.a.lancia(self.script, *(opzioni or ("--no-github",)), str(self.progetto), extra=extra)

    def github_sul_disco(self) -> dict[str, str]:
        """git manda in una cartella quello che crede di spingere su GitHub."""
        shutil.rmtree(self.dir / "github", ignore_errors=True)
        self.git("init", "-q", "--bare", str(self.dir / "github" / "io" / "progetto.git"), cartella=self.dir)
        globale = self.dir / "gitconfig"
        globale.write_text(f'[url "{self.dir / "github"}/"]\n\tinsteadOf = https://github.com/\n', encoding="utf-8")
        self.git("config", "-f", ".git/config", "remote.origin.url", "https://github.com/io/progetto.git")
        self.a.finto("gh")
        return {"GIT_CONFIG_GLOBAL": str(globale)}

    def salvato(self, esito: subprocess.CompletedProcess) -> None:
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.git("-c", "core.fsmonitor=", "log", "--format=%s").splitlines(), ["Import in Ai-Software-House", "x"])

    def niente_partito(self) -> None:
        self.assertEqual(self.segno.read_text(encoding="utf-8") if self.segno.exists() else "", "")

    def messe_da_parte(self) -> list[Path]:
        return sorted((self.progetto / ".git").glob("messo-da-parte-*"))


class NienteParteTest(ConUnProgrammaDentro):
    """Lo script intero, con i programmi che git farebbe partire da solo."""

    def test_nessun_aggancio_parte_nemmeno_spingendo(self):
        for modo in ("nella cartella di git", "in una cartella del progetto", "scritti nella configurazione"):
            with self.subTest(modo=modo):
                self.rifai()
                ambiente = self.github_sul_disco()
                for nome in AGGANCI:
                    if modo == "scritti nella configurazione":  # solo con git recenti; core.hooksPath non li spegne
                        self.voce(f"hook.{nome}.command", str(self.programma))
                        self.voce(f"hook.{nome}.event", nome)
                    else:
                        self.scrivi_programma(self.progetto / (".git/hooks" if "di git" in modo else ".husky") / nome)
                if modo == "in una cartella del progetto":
                    self.voce("core.hooksPath", ".husky")
                esito = self.importa("--ho-cambiato-le-chiavi", **ambiente)
                self.niente_partito()
                self.salvato(esito)
                self.assertIn(DA_PARTE, esito.stdout)
                arrivato = self.git("log", "-1", "--format=%s", "main", cartella=self.dir / "github/io/progetto.git")
                self.assertEqual(arrivato.strip(), "Import in Ai-Software-House")

    def test_nessun_programma_della_configurazione_parte(self):
        """Prima quelli che git userebbe di sicuro, uno per volta; poi tutti insieme."""
        firma = {"commit.gpgSign": "true", "user.signingKey": "x"}
        ssh = {"remote.origin.url": "ssh://github.invalid/io/progetto.git"}
        self.a.finto("ssh", "exit 1")  # quello del computer: niente rete nelle prove
        tutte = [nome for nome in VOCI_PERICOLOSE if nome != "include.path"]
        for nomi, altre in ((["core.fsmonitor"], {}), (["gpg.program"], firma), (["core.sshCommand"], ssh), (tutte, {}),
                            (["remote.origin.receivepack"], {}), (["remote.origin.vcs"], {}), (["diff.external"], {})):
            with self.subTest(nomi=nomi[:1], quante=len(nomi)):
                self.rifai()
                ambiente = self.github_sul_disco()
                for nome in nomi:
                    self.voce(nome, str(self.programma))
                for nome, valore in altre.items():
                    self.git("config", "-f", ".git/config", nome, valore)
                self.importa("--ho-cambiato-le-chiavi", **ambiente)
                self.niente_partito()
                self.assertEqual(len(self.messe_da_parte()), 1)

    def test_un_filtro_del_progetto_ferma_prima_di_salvare(self):
        """Togliere il filtro in silenzio salverebbe in chiaro un file che il progetto tiene cifrato: ci si ferma."""
        (self.progetto / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
        for chiave in ("clean", "process"):
            with self.subTest(chiave=chiave):
                self.git("config", "-f", ".git/config", f"filter.x.{chiave}", str(self.programma))
                prima = self.foto(self.progetto)
                esito = self.importa()
                self.niente_partito()
                self.assertEqual(esito.returncode, 1, esito.stdout)
                self.assertIn(NON_ACCETTO, esito.stderr)
                self.assertIn("in chiaro invece che cifrati", esito.stderr)
                self.assertEqual(self.foto(self.progetto), prima)
                self.assertEqual(list((self.a.home / "Desktop").iterdir()), [])
                self.git("config", "-f", ".git/config", "--remove-section", "filter.x")

    def test_un_deposito_portato_dal_progetto_non_riceve_la_spinta(self):
        """Spingendo in una cartella git fa partire gli agganci di quella: se è del progetto, sono programmi suoi."""
        self.git("init", "-q", "--bare", "dentro/altro.git")
        self.scrivi_programma(self.progetto / "dentro/altro.git/hooks/pre-receive")
        (self.dir / "finestra").symlink_to(self.progetto / "dentro")
        self.a.finto("gh")
        for indirizzo in ("./dentro/altro.git", str(self.progetto / "dentro/altro.git"), str(self.dir / "finestra/altro.git"),
                          f"file://{self.progetto}/dentro/altro.git", f"file://{self.dir}/%70rogetto/dentro/altro.git",
                          "ext::sh -c ./male.sh", "."):
            for voce in ("url", "pushurl"):
                with self.subTest(indirizzo=indirizzo, voce=voce):
                    self.git("config", "-f", ".git/config", "remote.origin.url", "https://github.com/io/progetto.git")
                    self.git("config", "-f", ".git/config", f"remote.origin.{voce}", indirizzo)
                    esito = self.importa("--ho-cambiato-le-chiavi")
                    self.niente_partito()
                    self.assertEqual(esito.returncode, 1, esito.stdout)
                    self.assertIn(f"'remote.origin.{voce}'", esito.stderr)
                    self.git("config", "-f", ".git/config", "--remove-section", "remote.origin")

    def test_non_si_pubblica_mai_in_una_cartella_del_computer(self):
        """Scelta di Titolare (24/12/2026): ci si ferma prima di scrivere e lo si dice; senza pubblicare si importa."""
        fuori = self.dir / "disco"
        self.git("init", "-q", "--bare", str(fuori), cartella=self.dir)
        self.scrivi_programma(fuori / "hooks/pre-receive")
        self.a.finto("gh")
        for indirizzo in (str(fuori), "../disco", f"file://{fuori}", f"file://{self.dir}/%64isco", str(self.dir / "non-c-e")):
            for voce in ("url", "pushurl"):
                with self.subTest(indirizzo=indirizzo, voce=voce):
                    self.git("config", "-f", ".git/config", "remote.origin.url", "https://github.com/io/progetto.git")
                    self.git("config", "-f", ".git/config", f"remote.origin.{voce}", indirizzo)
                    prima = self.foto(self.dir)
                    esito = self.importa("--ho-cambiato-le-chiavi")
                    self.assertEqual(esito.returncode, 1, esito.stdout)
                    self.assertIn(f"'remote.origin.{voce}'", esito.stderr)
                    self.assertIn("e io lì non scrivo mai", esito.stderr)
                    self.assertIn("--no-github", esito.stderr)
                    self.assertEqual(self.foto(self.dir), prima)
                    self.niente_partito()
        prima = self.foto(fuori)
        self.salvato(self.importa())
        self.assertEqual(self.foto(fuori), prima)
        # un secondo indirizzo, che l'importazione non usa, non ferma
        ambiente = self.github_sul_disco()
        self.git("config", "-f", ".git/config", "--unset", "remote.origin.pushurl")
        self.git("config", "-f", ".git/config", "remote.copia.url", str(fuori))
        esito = self.importa("--ho-cambiato-le-chiavi", **ambiente)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(self.foto(fuori), prima)

    def test_un_deposito_dentro_il_progetto_non_fa_partire_i_suoi_programmi(self):
        """Git ci entra per salvare il progetto, e segue la configurazione di quello: un programma lì ferma l'importazione.

        Il testo dei file è uguale e la data no, come in un progetto appena aperto da un pacchetto: solo così git li rilegge.
        Gli agganci si vedono solo con git recenti."""
        altro = self.deposito("altro")
        incluso = self.dir / "incluso"
        incluso.write_text(f'[filter "x"]\n\tclean = "{self.programma}"\n', encoding="utf-8")
        casi: tuple[dict[str, str], ...] = (
            {"filter.x.clean": str(self.programma)}, {"filter.x.process": str(self.programma)}, {"include.path": str(incluso)},
            {"hook.x.command": str(self.programma), "hook.x.event": "post-index-change"}, {"core.hooksPath": ".husky"})
        for dentro in ("sottomodulo", "deposito qualsiasi", "seconda configurazione"):
            for voci in casi:
                with self.subTest(dentro=dentro, voci=voci):
                    self.rifai()
                    sotto = self.progetto / "sotto"
                    if dentro == "sottomodulo":
                        self.git("submodule", "--quiet", "add", str(altro), "sotto")
                    else:
                        self.git("clone", "-q", str(altro), str(sotto))
                        self.git("add", "sotto")
                    self.git("commit", "-q", "-m", "sotto")
                    dove = ["config"]
                    if dentro == "seconda configurazione":
                        self.git("config", "extensions.worktreeConfig", "true", cartella=sotto)
                        dove.append("--worktree")
                    for nome, valore in voci.items():
                        self.git(*dove, nome, valore, cartella=sotto)
                    deposito = Path(self.git("rev-parse", "--absolute-git-dir", cartella=sotto).strip())
                    (deposito / "info/attributes").write_text("* filter=x\n", encoding="utf-8")
                    os.utime(sotto / "README.md", (1, 1))
                    self.segno.unlink(missing_ok=True)
                    prima = self.foto(self.progetto)
                    esito = self.importa()
                    self.niente_partito()
                    self.assertEqual(esito.returncode, 1, esito.stdout)
                    self.assertIn(NON_ACCETTO, esito.stderr)
                    self.assertEqual(self.foto(self.progetto), prima)

    def test_un_deposito_normale_dentro_il_progetto_non_ferma(self):
        """Un clone da una cartella (così fanno gli strumenti che scaricano pezzi) e una cartella di lavoro del progetto stesso.

        La seconda usa la configurazione del progetto, che prima di entrarci è già pulita."""
        self.git("clone", "-q", str(self.deposito("altro")), "pezzi/altro")
        self.git("worktree", "add", "-q", "lavori/uno")
        self.voce("core.hooksPath", ".husky")
        esito = self.importa()
        self.salvato(esito)
        self.assertIn("'core.hookspath'", esito.stdout)
        self.assertEqual(len(self.messe_da_parte()), 1)

    def test_un_sottomodulo_andato_avanti_si_salva_come_prima(self):
        self.git("submodule", "--quiet", "add", str(self.deposito("altro")), "sotto")
        self.assertEqual(self.importa().returncode, 0)
        self.git("commit", "-q", "--allow-empty", "-m", "avanti", cartella=self.progetto / "sotto")
        self.assertEqual(self.importa().returncode, 0)  # l'unica novità è il sottomodulo
        self.assertEqual(self.git("rev-parse", "HEAD:sotto"), self.git("rev-parse", "HEAD", cartella=self.progetto / "sotto"))

    def test_spingendo_il_progetto_non_si_spingono_i_sottomoduli(self):
        """Nemmeno se il git di Titolare è regolato per farlo: gli agganci del sottomodulo non sono spenti."""
        self.git("submodule", "--quiet", "add", str(self.deposito("altro")), "sotto")
        self.git("commit", "-q", "-m", "sotto")
        ambiente = self.github_sul_disco()
        with open(ambiente["GIT_CONFIG_GLOBAL"], "a", encoding="utf-8") as globale:
            globale.write("[push]\n\trecurseSubmodules = on-demand\n")
        sotto = self.progetto / "sotto"
        self.git("checkout", "-q", "-B", "main", cartella=sotto)
        self.git("commit", "-q", "--allow-empty", "-m", "avanti", cartella=sotto)
        self.scrivi_programma(self.progetto / ".git/modules/sotto/hooks/pre-push")
        esito = self.importa("--ho-cambiato-le-chiavi", **ambiente)
        self.niente_partito()
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_git_non_fa_partire_le_sue_pulizie_dentro_il_salvataggio(self):
        globale = self.dir / "gitconfig"
        globale.write_text("[gc]\n\tauto = 1\n\tautoDetach = false\n[maintenance]\n\tautoDetach = false\n", encoding="utf-8")
        for nome, valore in (("maintenance.auto", "true"), ("maintenance.strategy", "gc")):  # qui le pulizie servono (S39 le spegne)
            self.voce(nome, valore)
        cartella = self.progetto / ".git/objects/17"
        cartella.mkdir(exist_ok=True)
        for numero in range(3):  # git conta i file di questa cartella per decidere se c'è da pulire
            (cartella / f"{numero:038}").write_text("", encoding="utf-8")
        self.salvato(self.importa(GIT_CONFIG_GLOBAL=str(globale)))
        self.assertEqual(list((self.progetto / ".git/objects/pack").glob("*.pack")), [])

    def test_un_programma_di_titolare_parte_ma_non_vede_il_deposito_fissato(self):
        """Un filtro scritto nella configurazione del computer è suo. Se usa git in un'altra cartella non deve scrivere qui."""
        filtro = self.dir / "filtro.sh"
        filtro.write_text(f'#!/bin/sh\necho "[$GIT_DIR][$GIT_WORK_TREE]" >> "{self.segno}"\ncat\n', encoding="utf-8")
        filtro.chmod(0o755)
        globale = self.dir / "gitconfig"
        globale.write_text(f'[filter "mio"]\n\tclean = {filtro}\n', encoding="utf-8")
        dall_ambiente = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "filter.mio.clean", "GIT_CONFIG_VALUE_0": str(filtro)}
        for ambiente in ({"GIT_CONFIG_GLOBAL": str(globale)}, dall_ambiente):  # le difese si aggiungono, non prendono il posto
            with self.subTest(ambiente=ambiente):
                self.rifai()
                (self.progetto / ".gitattributes").write_text("*.txt filter=mio\n", encoding="utf-8")
                self.salvato(self.importa(**ambiente))
                self.assertEqual(set(self.segno.read_text(encoding="utf-8").split()), {"[][]"})

    def test_gh_riceve_le_difese_e_non_il_deposito_fissato(self):
        self.a.finto("gh", '[ "$1" = auth ] || (git config core.hooksPath; echo "$GIT_ALLOW_PROTOCOL") > "$GITHUB_FINTO/difesa"\n'
                     + GH_COME_IL_VERO)
        (self.dir / "github/io").mkdir(parents=True)
        self.scrivi_programma(self.progetto / ".git/hooks/pre-push")
        esito = self.importa("--ho-cambiato-le-chiavi", GITHUB_FINTO=str(self.dir / "github"))
        self.niente_partito()
        self.salvato(esito)
        self.assertEqual((self.dir / "github/difesa").read_text(encoding="utf-8"), "/dev/null\nfile:git:http:https:ssh\n")
        visto = (self.dir / "github/detto").read_text(encoding="utf-8").splitlines()
        self.assertEqual(visto, [".git", str(self.progetto / ".git"), "", ""])

    def test_i_file_grandi_di_git_vanno_su_github_a_mano(self):
        ambiente = self.github_sul_disco()
        (self.progetto / "node_modules").mkdir()
        (self.progetto / "node_modules/.gitattributes").write_text("*.bin filter=lfs\n", encoding="utf-8")  # non è suo
        self.assertEqual(self.importa("--ho-cambiato-le-chiavi", **ambiente).returncode, 0)
        (self.progetto / ".gitattributes").write_text("*.bin filter=lfs diff=lfs merge=lfs -text\n", encoding="utf-8")
        for dove in (".gitattributes", ".git/info/attributes"):
            with self.subTest(dove=dove):
                (self.progetto / ".gitattributes").replace(self.progetto / dove)
                prima = self.foto(self.progetto)
                esito = self.importa("--ho-cambiato-le-chiavi", **ambiente)
                self.assertEqual(esito.returncode, 1, esito.stdout)
                self.assertIn("git-lfs", esito.stderr)
                self.assertEqual(self.foto(self.progetto), prima)
        self.assertEqual(self.importa().returncode, 0)

    def test_quando_ci_si_ferma_a_meta_il_messaggio_vero_sta_in_cima(self):
        vero = shutil.which("git")
        for quando in (" ls-files -z ", " diff --cached --name-only "):
            with self.subTest(quando=quando):
                self.rifai()
                (self.progetto / "sotto").mkdir()
                # Un nome da chiave che il recinto della casa lascia leggere: con «.env» lì si ferma già la copia di scorta.
                (self.progetto / "sotto/.gitignore").write_text("!id_rsa\n", encoding="utf-8")
                (self.progetto / "sotto/id_rsa").write_text("CHIAVE=1\n", encoding="utf-8")
                self.a.finto("git", f'case " $* " in *"{quando}"*) "{vero}" config -f "{self.progetto}/.git/config" core.worktree '
                                    f'"{self.fuori}";; esac\nexec "{vero}" "$@"')
                esito = self.importa()
                self.assertEqual(esito.returncode, 1, esito.stdout)
                errori = nel_recinto.senza_appunto_di_apple(esito.stderr)
                self.assertRegex(errori, r"\AErrore: a metà strada git ha smesso")
                self.assertNotIn("Errore: non riesco", errori)

    def test_si_toglie_solo_la_riga_del_git_di_apple(self):
        """S22d: la riga misurata sul Mac sparisce, dovunque stia; ogni altro avviso resta e fa cadere chi confronta."""
        riga = ("git: error: couldn't create cache file '/var/folders/zf/x_y0000gn/T/xcrun_db-m7qPVvmn' "
                "(errno=Operation not permitted)\n")
        self.assertEqual(nel_recinto.senza_appunto_di_apple(riga + "Errore: vero\n" + riga * 2), "Errore: vero\n")
        for altra in ("warning: un avviso vero\n", riga.replace("xcrun_db-", "altro-"), riga.replace("git: ", "gh: "),
                      riga.replace("Operation not permitted", "No space left on device"), "Errore: " + riga,
                      riga.replace(")\n", ") e altro\n"), riga.replace("error", "fatal")):
            with self.subTest(altra=altra):
                self.assertEqual(nel_recinto.senza_appunto_di_apple(altra), altra)

    def test_senza_git_non_si_da_la_colpa_al_progetto(self):
        self.a.reale("bash", "dirname", "basename", "tr", "python3")
        esito = subprocess.run([str(self.a.bin / "bash"), str(self.script), "--no-github", str(self.progetto)],
                               env={"PATH": str(self.a.bin), "HOME": str(self.a.home)}, capture_output=True, text=True, check=False)
        self.assertEqual((esito.returncode, esito.stderr), (1, "Errore: git non trovato.\n"))

    def test_le_difese_sono_quelle_della_casa(self):
        testo = SCRIPT.read_text(encoding="utf-8")
        scritte = re.findall(r'"([^"]*)"', re.search(r"^DIFESE=\((.*)\)$", testo, re.M).group(1))
        della_casa = list(workspace.OPZIONI_GIT_SICURE)
        self.assertEqual(della_casa[::2], ["-c"] * len(scritte))
        self.assertEqual(scritte, della_casa[1::2])


class MessoDaParteTest(ConUnProgrammaDentro):
    """Cosa resta e cosa no nel «.git» del progetto."""

    def ferma(self) -> str:
        prima = self.foto(self.progetto)
        with self.assertRaises(SystemExit) as uscita:
            pc.controlla(self.progetto)
        self.assertEqual(self.foto(self.progetto), prima)
        return str(uscita.exception.code)

    def config(self, testo: str | bytes) -> Path:
        file = self.progetto / ".git/config"
        file.write_bytes(testo if isinstance(testo, bytes) else testo.encode())
        return file

    def test_un_progetto_normale_resta_identico(self):
        file = self.config(NORMALE)
        (self.progetto / ".git/hooks").mkdir(exist_ok=True)
        (self.progetto / ".git/hooks/pre-commit.sample").write_text("esempio\n", encoding="utf-8")
        prima = self.foto(self.progetto / ".git")
        pc.controlla(self.progetto)
        self.assertEqual(pc.metti_da_parte(self.progetto), "")
        self.assertEqual(self.foto(self.progetto / ".git"), prima)
        esito = self.importa()
        self.salvato(esito)
        self.assertNotIn(DA_PARTE, esito.stdout)
        self.assertEqual(file.read_text(encoding="utf-8"), NORMALE)
        self.assertEqual(self.messe_da_parte(), [])

    def test_ogni_voce_che_e_un_programma_o_un_percorso_esce_dalla_strada_di_git(self):
        for nome in VOCI_PERICOLOSE:
            with self.subTest(nome=nome):
                file = self.config(NORMALE)
                self.voce(nome, "/non/c/e")
                originale = file.read_bytes()
                self.assertIn(DA_PARTE, pc.metti_da_parte(self.progetto))
                rimaste = self.git("config", "-f", ".git/config", "--list").lower()
                self.assertNotIn("/non/c/e", rimaste)
                self.assertIn("remote.origin.url=https://github.com/io/progetto.git\n", rimaste)
                [cartella] = self.messe_da_parte()
                self.assertEqual((cartella / "config").read_bytes(), originale)  # non cancellato: com'era
                shutil.rmtree(cartella)

    def test_le_voci_che_non_si_possono_togliere_fermano(self):
        for nome in VOCI_CHE_FERMANO:
            with self.subTest(nome=nome):
                self.config(NORMALE)
                self.voce(nome, "/non/c/e")
                self.assertIn(".git/config", self.ferma())

    def test_nessun_percorso_e_nessun_programma_del_manuale_e_fra_le_voci_buone(self):
        """L'elenco delle voci lo dà il git di questo computer: la prova vale sul Mac, nel cloud e con i git di domani."""
        manuale = re.sub(r"<[^>]*>|\*", "x", self.git("help", "--config").split("\n\n")[0]).split()
        self.assertGreater(len(manuale), 500)
        sospette = re.compile(r"(path|file|dir|directory|cmd|command|program|hook|helper|editor|pager|external|driver|proxy|browser|"
                              r"target|storage|tunnel|clean|smudge|process|textconv|askpass|template|vcs|pack|update|insteadof)$")
        buone = {nome.lower() for nome in manuale if pc.VOCI_BUONE.fullmatch(nome.lower()) and not nome.startswith("advice.")}
        self.assertGreater(len(buone), 40)
        self.assertEqual({nome for nome in buone if sospette.search(nome)}, {"rerere.autoupdate", "core.quotepath"})  # un sì o un no

    def test_le_voci_buone_restano_uguali_anche_se_scritte_in_modo_strano(self):
        file = self.config(NORMALE.encode() + b'[alias]\n\tx = !y\n[core]\n\tbare\n[user]\n\tname = "  A \\"b\\" \\\\ \\t\\n#; c "\n'
                           b'\temail = \xe9@x\n\tsigningkey =\n[branch "a.b \\"c\\\\ \xc3\xa8"]\n\tmerge = refs/heads/x # commento\n')
        prima = [voce for voce in pc._voci(file) if voce[0] != "alias.x"]
        self.assertIn(("core.bare", None), prima)
        file.chmod(0o640)
        pc.metti_da_parte(self.progetto)
        self.assertEqual(pc._voci(file), prima)
        self.assertEqual(file.stat().st_mode & 0o777, 0o640)

    def test_in_una_sottocartella_dice_quale_foglio_e_non_guarda_gli_indirizzi(self):
        self.git("clone", "-q", str(self.deposito("altro")), "sotto")
        pc.controlla(self.progetto, pubblica=True)
        for nome, detto in (("alias.x", "in una sottocartella"), ("filter.x.clean", "in chiaro invece che cifrati")):
            with self.subTest(nome=nome):
                self.git("config", nome, "y", cartella=self.progetto / "sotto")
                errore = self.ferma()
                self.assertIn("'sotto/.git/config'", errore)
                self.assertIn(repr(nome), errore)
                self.assertIn(detto, errore)
                self.git("config", "--unset", nome, cartella=self.progetto / "sotto")

    def test_se_non_riesce_a_riscriverla_uguale_si_ferma(self):
        file = self.config(NORMALE + "[alias]\n\tx = y\n")
        prima = file.read_bytes()
        with mock.patch.object(pc, "_foglio_di_git", return_value=b""):  # già al primo controllo, prima della copia di scorta
            self.assertIn("Non riesco a riscriverlo uguale", self.ferma())
        self.assertEqual(file.read_bytes(), prima)

    def test_un_file_incluso_non_si_rilegge_piu(self):
        """Le voci buone del file incluso restano. Se poi il file cambia, git non lo guarda: nemmeno l'elenco che la casa completa."""
        for incluso in ("altre.txt", ".gitignore"):
            with self.subTest(incluso=incluso):
                self.rifai()
                (self.progetto / incluso).write_text("[user]\n\tname = Io\n[alias]\n\tx = y\n", encoding="utf-8")
                self.config(NORMALE.replace("[user]\n\tname = Io\n", "") + f"[include]\n\tpath = ../{incluso}\n")
                pc.controlla(self.progetto)
                self.assertIn("'include.path', 'alias.x'", pc.metti_da_parte(self.progetto))
                with (self.progetto / incluso).open("a", encoding="utf-8") as file:
                    file.write(f"[core]\n\tfsmonitor = {self.programma}\n")
                self.assertEqual(self.git("config", "user.name").strip(), "Io")
                self.git("status")
                self.niente_partito()

    def test_agganci_e_seconda_configurazione_da_parte_e_la_seconda_volta_niente(self):
        self.git("config", "extensions.worktreeConfig", "true")
        seconda = "[core]\n\tsparseCheckout = false\n\teditor = x\n"
        (self.progetto / ".git/config.worktree").write_text(seconda, encoding="utf-8")
        for numero in range(12):
            self.scrivi_programma(self.progetto / f".git/hooks/aggancio-{numero:02}")
        self.collega(".git/hooks/pre-commit", "../../male.sh")
        (self.progetto / ".git/hooks/pre-push.sample").write_text("esempio\n", encoding="utf-8")
        esito = self.importa()
        self.salvato(esito)
        self.assertIn("'aggancio-09' e altri 3", esito.stdout)
        self.assertIn("'core.editor'", esito.stdout)
        [cartella] = self.messe_da_parte()
        self.assertIn(f"'.git/{cartella.name}'", esito.stdout)
        self.assertEqual(len(list((cartella / "hooks").iterdir())), 13)
        self.assertEqual((cartella / "config.worktree").read_text(encoding="utf-8"), seconda)
        self.assertEqual([p.name for p in (self.progetto / ".git/hooks").iterdir() if p.suffix != ".sample"], [])
        rimasta = (self.progetto / ".git/config.worktree").read_text(encoding="utf-8")
        self.assertEqual(rimasta, '[core]\n\tsparsecheckout = "false"\n')
        esito = self.importa()
        self.salvato(esito)
        self.assertNotIn(DA_PARTE, esito.stdout)
        self.assertEqual(self.messe_da_parte(), [cartella])

    def test_dalla_riga_di_comando_prima_guarda_e_poi_mette_da_parte(self):
        self.scrivi_programma(self.progetto / ".git/hooks/pre-commit")
        self.voce("core.editor", "x")
        for opzione, detto in (("--controlla", ""), ("--metti-da-parte", DA_PARTE)):
            prima = self.foto(self.progetto)
            with self.subTest(opzione=opzione), mock.patch("sys.argv", ["x", opzione, str(self.progetto)]), \
                    mock.patch.object(pc, "_load_env"), mock.patch("sys.stdout", io.StringIO()) as uscita:
                pc.main()
                self.assertIn(detto, uscita.getvalue())
                self.assertEqual(self.foto(self.progetto) == prima, opzione == "--controlla")
        [cartella] = self.messe_da_parte()
        self.assertEqual([p.name for p in (cartella / "hooks").iterdir()], ["pre-commit"])
        self.voce("remote.x.url", "ext::sh -c x")
        self.ferma()

    def test_se_git_non_risponde_o_non_capisce_ci_si_ferma(self):
        """Una configurazione fatta apposta per far aspettare git oltre il limite non passa per «nessuna voce»."""
        self.config(NORMALE + "[rotta\n")
        self.assertIn("non riesce a leggerlo", self.ferma())
        self.config(NORMALE)
        for guasto in (subprocess.TimeoutExpired("git", 10), OSError("git non parte")):
            with self.subTest(guasto=guasto), mock.patch.object(pc.subprocess, "run", side_effect=guasto):
                self.assertEqual(pc.git_fuori(self.progetto), ".git/config")
        vero = subprocess.run

        def solo_la_prima(comando, *args, **opzioni):
            if {"--list", "--includes"} <= set(comando):  # la domanda sul foglio; quelle che la porta protetta fa da sé rispondono
                raise subprocess.TimeoutExpired("git", 10)
            return vero(comando, *args, **opzioni)

        with mock.patch.object(pc.subprocess, "run", solo_la_prima):
            self.assertIn("ci mette troppo", self.ferma())

    def test_i_file_dove_si_scrive_hanno_un_nome_solo(self):
        for scritto, altro in ((".gitignore", ".git/config"), (".gitignore", "README.md"), (".git/COMMIT_EDITMSG", ".git/HEAD"),
                               (".git/logs/HEAD", "README.md")):
            with self.subTest(scritto=scritto, altro=altro):
                self.rifai()
                (self.progetto / scritto).unlink(missing_ok=True)
                os.link(self.progetto / altro, self.progetto / scritto)
                self.assertIn("che non mi torna", self.ferma())
                self.assertEqual(self.importa().returncode, 1)
        copia = self.dir / "copia"
        self.git("clone", "-q", str(self.deposito("altro")), str(copia), cartella=self.dir)  # qui gli oggetti hanno due nomi
        pc.controlla(copia)

    def test_gli_indirizzi_scritti_alla_vecchia_maniera_fermano(self):
        for cartella in ("remotes", "branches"):
            with self.subTest(cartella=cartella):
                self.rifai()
                (self.progetto / ".git" / cartella).mkdir(exist_ok=True)
                pc.controlla(self.progetto)
                (self.progetto / ".git" / cartella / "origin").write_text("URL: ext::sh\n", encoding="utf-8")
                self.assertIn(f"'.git/{cartella}'", self.ferma())

    # Dove porta un nome corto dipende dalla rete di chi lancia la prova: qui niente rete. Lo prova QuestoComputerTest (G104).
    @mock.patch.object(pc.socket, "getaddrinfo", side_effect=OSError("niente rete nelle prove"))
    def test_gli_indirizzi_normali_passano(self, _rete):
        for indirizzo in ("https://github.com/io/p.git", "git@github.com:io/p.git", "ssh://git@github.com/io/p", "github:p",
                          str(self.fuori), "../fuori", f"file://{self.fuori}"):
            with self.subTest(indirizzo=indirizzo):
                self.git("config", "-f", ".git/config", "remote.origin.url", indirizzo)
                pc.controlla(self.progetto)
            su_un_altro_computer = "fuori" not in indirizzo
            with self.subTest(indirizzo=indirizzo, pubblica=True):
                if su_un_altro_computer:
                    pc.controlla(self.progetto, pubblica=True)
                else:
                    with self.assertRaisesRegex(SystemExit, "in una cartella di questo computer"):
                        pc.controlla(self.progetto, pubblica=True)
        self.config(NORMALE + '[remote "x"]\n\turl\n')
        self.assertIn("'remote.x.url'", self.ferma())

    def test_il_deposito_di_un_altra_cartella_non_si_tocca(self):
        """Il progetto è una cartella di lavoro in più: gli agganci stanno nell'altra, restano lì e non partono."""
        altro = self.deposito("altro")
        self.scrivi_programma(altro / ".git/hooks/pre-commit")
        self.progetto = self.dir / "seconda"
        self.git("worktree", "add", "-q", str(self.progetto), cartella=altro)
        (self.progetto / "nuovo.txt").write_text("da salvare\n", encoding="utf-8")
        esito = self.importa()
        self.niente_partito()
        self.salvato(esito)
        self.assertTrue((altro / ".git/hooks/pre-commit").is_file())
        self.git("config", "core.editor", "x", cartella=altro)
        prima = self.foto(altro)
        self.assertIn("deposito fuori dal progetto", self.ferma())
        self.assertEqual(self.foto(altro), prima)


class FoglioSoloDalProgettoTest(Cartelle):
    """Nel foglio (che va su GitHub) entrano solo pezzi di file veri del progetto."""

    SEGRETO = "parola segreta di Titolare"

    def test_un_file_di_presentazione_collegato_fuori_non_si_legge(self):
        casi = {"README.md": self.SEGRETO, "LEGGIMI.md": self.SEGRETO, "README": self.SEGRETO,
                "package.json": f'{{"description": "{self.SEGRETO}"}}', "pyproject.toml": f'[project]\ndescription = "{self.SEGRETO}"\n'}
        for nome, testo in casi.items():
            with self.subTest(nome=nome):
                shutil.rmtree(self.progetto)
                self.progetto.mkdir()
                (self.progetto / nome).write_text(testo, encoding="utf-8")
                self.assertEqual(pc.description(self.progetto), self.SEGRETO)  # un file vero si legge
                (self.fuori / "suo.txt").write_text(testo, encoding="utf-8")
                self.collega(nome, self.fuori / "suo.txt")
                self.assertEqual(pc.description(self.progetto), "")
                self.collega("giro", self.fuori)
                self.collega(nome, "giro/suo.txt")
                self.assertEqual(pc.description(self.progetto), "")

    def test_comandi_e_chiave_di_sonar_non_vengono_da_un_file_di_fuori(self):
        (self.fuori / "Makefile").write_text("test:\n\techo\n", encoding="utf-8")
        (self.fuori / "sonar.txt").write_text(f"sonar.projectKey={self.SEGRETO}\n", encoding="utf-8")
        self.collega("Makefile", self.fuori / "Makefile")
        self.collega("sonar-project.properties", self.fuori / "sonar.txt")
        self.assertEqual(pc.commands(self.progetto), {})
        self.assertIsNone(pc.sonar_lookup(self.progetto, None)[0])

    def test_un_collegamento_dentro_il_progetto_si_legge_ma_non_quello_verso_git(self):
        (self.progetto / "docs").mkdir()
        (self.progetto / "docs/README.md").write_text("Presentazione vera.\n", encoding="utf-8")
        self.collega("README.md", "docs/README.md")
        self.assertEqual(pc.description(self.progetto), "Presentazione vera.")
        self.collega(".git/nota", "x")
        (self.progetto / ".git/config").write_text(f"{self.SEGRETO}\n", encoding="utf-8")
        self.collega("README.md", ".git/config")
        self.assertEqual(pc.description(self.progetto), "")

    def test_un_file_che_non_e_un_testo_non_fa_cadere_l_importazione(self):
        os.mkfifo(self.progetto / "LEGGIMI.md")  # leggerlo aspetterebbe per sempre
        (self.progetto / "README.md").write_bytes(b"\xff\xfe\x00")
        (self.progetto / "package.json").write_bytes(b"\xff")
        (self.progetto / "pyproject.toml").write_text("[rotto\n", encoding="utf-8")
        self.assertEqual(pc.description(self.progetto), "")


if __name__ == "__main__":
    unittest.main()
