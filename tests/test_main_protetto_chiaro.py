"""Ordini K66, K67, K68 (sessione L96): il guardiano dei rami principali legge il comando dopo averlo pulito.

K66: sorveglia tutti i file dove git legge le sue impostazioni, non solo `.git/config`, e ferma `git config -e`.
K67: pulisce il comando dalle stranezze semplici, rilegge i comandi annidati e, davanti a un invio che non sa
leggere per intero, si ferma e chiede di scriverlo in chiaro.
K68: non si salta il lucchetto di git (`--no-verify`, `core.hooksPath`, i file dei ganci).
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

GANCIO = Path(mp.__file__).resolve()
LUCCHETTO = GANCIO.parent.parent / "git-hooks"
CANCELLA_SVILUPPO = "printf '[remote \"origin\"]\\n\\tpush = :sviluppo\\n'"

# Comandi di tutti i giorni, presi dai fogli delle sessioni e da tools/session_sync.sh: non si fermano mai.
COMANDI_NORMALI = (
    "git push -u origin ai/x", "git push origin --delete ai/x", "git push origin ai/x", "git push -q origin HEAD:ai/x",
    "git push origin ai/x 2>&1 | tail -3", "git push --dry-run origin ai/x >/dev/null",
    "git log $(git merge-base HEAD origin/sviluppo)..HEAD --oneline", "git log --oneline `git merge-base origin/sviluppo HEAD`..",
    "for f in *.py; do wc -l \"$f\"; done", "for f in tests/test_main*.py; do echo $f; done", "echo $HOME",
    "python3 -c \"print(1)\"", "python3 -c 'import sys; print(sys.version)'", "git fetch --quiet origin sviluppo",
    "git status --short", "git diff --stat origin/sviluppo...HEAD", "git commit -qm \"Per: prova\"", "git -C work/x status",
    "git worktree list", "cd /tmp && ls", "tools/session_sync.sh start l96-lavoro", "tools/session_sync.sh status",
    "git rev-parse --abbrev-ref HEAD", "gh pr view 961 --json state", "gh api repos/{owner}/{repo}/pulls",
    "gh pr create --draft --base sviluppo --head ai/x --title t --body b", "git branch --show-current",
    "git log -1 --format=%H", "ls tools/git-hooks", "cat ~/.gitconfig", "git config --list --show-origin",
    "cd \"$TMPDIR\" && echo x > out.txt", "wt=$(tools/session_sync.sh start x) && cd \"$wt\" && git status",
    "git rebase origin/sviluppo", "git merge --no-edit FETCH_HEAD", "git branch -d ai/vecchio",
    ".venv/bin/python -m unittest tests.test_main_protetto_pr", "grep -rn main_protetto tests/ | head",
    "git -c user.name=t -c user.email=t@t commit -qm uno", "tmp=$(mktemp -d) && echo x > \"$tmp/a.txt\" && rm -rf \"$tmp\"",
    "gh api -X POST repos/{owner}/{repo}/issues/1/comments -f body='costa $5'", "git -C \"$wt\" fetch --quiet origin sviluppo",
    "git -C \"$wt\" branch --unset-upstream 2>/dev/null || true", "git config --global --get user.name",
    "git config --get core.hooksPath", "cat tools/git-hooks/pre-push", "cp tools/git-hooks/pre-push /tmp/copia",
    "sh tools/install_git_hooks.sh", "if [ -d .git ]; then echo si; fi", "{ echo a; echo b; } > /tmp/due.txt",
    "x=$(git rev-parse HEAD); echo $x", "git push origin ai/x </dev/null", "env -i PATH=/usr/bin git status",
    "bash -c 'echo ciao'", "eval echo ciao", "echo ai/x | xargs echo",
)


class Base(unittest.TestCase):
    def fermati(self, comandi, motivo=None):
        for c in comandi:
            with self.subTest(c):
                risultato = mp.decidi(c, "ai/x")
                self.assertTrue(risultato and risultato[0] == "blocca", c)
                if motivo:
                    self.assertEqual(risultato[1], motivo, c)

    def liberi(self, comandi):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, "ai/x"), c)


class TestK66FileDiImpostazioni(Base):
    """K66: ogni file dove git legge le impostazioni, dentro e fuori dal progetto."""

    def test_le_forme_della_nota(self):
        self.fermati((f"{CANCELLA_SVILUPPO} >> ~/.gitconfig", "echo x >> \"$HOME/.gitconfig\"",
                      "echo x >> ${HOME}/.gitconfig", "echo x | tee -a ~/.config/git/config",
                      "git config extensions.worktreeConfig true", "echo x >> .git/config.worktree",
                      "GIT_EDITOR=\"printf x >>\" git config -e", "git config --global -e"))

    def test_ogni_file_dell_elenco(self):
        self.fermati(("echo x > \"$XDG_CONFIG_HOME/git/config\"", "sed -i '' s/a/b/ /etc/gitconfig",
                      "cp /tmp/c ~/.gitconfig", "dd of=/home/u/.gitconfig if=/tmp/c", "ln -sf /tmp/c ~/.gitconfig",
                      "echo x >> .git/worktrees/l96/config.worktree", "cd .git && echo x >> config.worktree",
                      "echo x >> /home/u/casa/.git/worktrees/l96/config.worktree", "mv /tmp/c /opt/homebrew/etc/gitconfig",
                      "echo x | tee ~/.gitconfig"), mp.MOTIVO_TUTTI)

    def test_chiavi_vietate(self):
        self.fermati(("git config extensions.worktreeConfig true", "git -c extensions.worktreeConfig=true push origin ai/x",
                      "git config --worktree extensions.worktreeConfig true", "git config --global include.path /tmp/c",
                      "git config --system includeIf.gitdir:~/x.path /tmp/c", "git config --file ~/.gitconfig include.path x",
                      "git config set --global include.path /tmp/c"), mp.MOTIVO_TUTTI)

    def test_editor_sempre_vietato(self):
        self.fermati(("git config -e", "git config --edit", "git config --global --edit", "git config --ed",
                      "env EDITOR=vi git config --edit", "VISUAL=x git config --system -e", "git config --list -e",
                      "GIT_EDITOR=\"printf x >>\" git config -e", "git config edit"), mp.MOTIVO_TUTTI)

    def test_leggere_resta_libero(self):
        self.liberi(("cat ~/.gitconfig", "git config --global --get user.name", "git config --list --show-origin",
                     "echo x > gitconfig.md", "grep push ~/.config/git/config", "cp ~/.gitconfig /tmp/copia",
                     "cat .git/config.worktree", "git config --global user.name Prova", "less /etc/gitconfig",
                     "git config --unset include.path", "echo x > config.worktree.txt"))


class TestK67Pulizia(Base):
    """K67: le parole davanti, il percorso, le maiuscole, la redirezione attaccata, i separatori."""

    def test_parole_davanti(self):
        self.fermati(("env git push origin :sviluppo", "command git push origin --delete sviluppo",
                      "nohup git push origin :sviluppo", "exec git push origin -d sviluppo", "time git push origin :sviluppo",
                      "! git push origin :sviluppo", "GIT_TRACE=0 git push origin :sviluppo",
                      "GIT_DIR=.git git push origin :sviluppo", "builtin command git push origin :sviluppo",
                      "env -u X git push origin :sviluppo", "nice -n 5 git push origin :sviluppo",
                      "timeout 30 git push origin :sviluppo", "time -p env -i git push origin :sviluppo",
                      "sudo -u io git push origin :sviluppo"), mp.MOTIVO_CANCELLA)

    def test_nome_del_programma(self):
        self.fermati(("/usr/bin/git push origin :sviluppo", "GIT push origin :sviluppo", "/usr/bin/GIT push origin :sviluppo",
                      "\\git push origin :sviluppo", "g\"\"it push origin :sviluppo", "git PUSH origin :sviluppo",
                      "/opt/homebrew/bin/Git push origin --delete main"), mp.MOTIVO_CANCELLA)

    def test_redirezione_attaccata(self):
        self.fermati(("git push origin --delete sviluppo>/dev/null", "git push origin :sviluppo>/dev/null",
                      "git push origin --delete sviluppo>>log", "git push origin -d main</dev/null",
                      "git push origin --delete sviluppo&>/dev/null"), mp.MOTIVO_CANCELLA)

    def test_separatori(self):
        self.fermati(("true & git push origin :sviluppo", "(git push origin :sviluppo)", "{ git push origin :sviluppo; }",
                      "if true; then git push origin :sviluppo; fi", "for x in 1; do git push origin :sviluppo; done",
                      "if false; then :; else git push origin :sviluppo; fi", "while false; do :; done; git push origin :sviluppo",
                      "cat <(git push origin :sviluppo)", "git push origin :sviluppo |& cat"), mp.MOTIVO_CANCELLA)

    def test_pushd_vale_cd(self):
        self.fermati(("pushd .git && printf x >> config", "pushd .git; echo x > config; popd",
                      "pushd ../.git >/dev/null && echo x >> config", "pushd -q .git && echo x >> config"), mp.MOTIVO_TUTTI)


class TestK67Annidati(Base):
    """K67: il testo dentro `sh -c`, `eval`, `$(…)`, gli apici inversi e simili è un comando a sé."""

    def test_comandi_dentro_un_altro(self):
        self.fermati(("sh -c 'git push origin :sviluppo'", "bash -c \"git push origin --delete sviluppo\"",
                      "zsh -lc 'git push origin :sviluppo'", "bash -o pipefail -c 'git push origin :sviluppo'",
                      "eval git push origin :sviluppo", "eval \"git push origin :sviluppo\"",
                      "echo $(git push origin :sviluppo)", "x=`git push origin :sviluppo`", "echo \"$(git push origin :sviluppo)\"",
                      "env -S 'git push origin :sviluppo'",
                      "alias g='git push origin :sviluppo'", "sh <<'FINE'\ngit push origin :sviluppo\nFINE"),
                     mp.MOTIVO_CANCELLA)

    def test_annidati_profondi(self):
        self.fermati(("sh -c \"bash -c 'eval git push origin :sviluppo'\"",
                      "echo $(echo $(echo $(git push origin --delete sviluppo)))"), mp.MOTIVO_CANCELLA)

    def test_troppo_profondo_si_ferma(self):
        comando = "git status"
        for _ in range(mp._PROFONDITA + 2):
            comando = f"echo $({comando})"
        self.fermati((comando,), mp.MOTIVO_CHIARO)

    def test_xargs(self):
        self.fermati(("echo sviluppo | xargs git push origin --delete", "echo :sviluppo | xargs -I{} git push origin {}",
                      "printf main | xargs -n 1 git push origin --delete", "echo x | xargs git config alias.p",
                      "find . -name x -exec git push origin {} +",
                      "find . -maxdepth 0 -exec git push origin :sviluppo \\;"), mp.MOTIVO_CHIARO)


class TestK67NelDubbioFermo(Base):
    """K67: un invio o una scrittura di impostazioni che contiene ancora un pezzo che il guardiano non sa leggere."""

    def test_nome_non_scritto_per_intero(self):
        self.fermati(("B=sviluppo; git push origin :$B", "git push origin --delete $'sviluppo'",
                      "git push origin \"$(echo :sviluppo)\"", "git push origin :${B}", "git push origin :svilupp?",
                      "git push origin :svilupp[o]", "git push origin :sviluppo{,}", "git push $R ai/x",
                      "git -c $K push origin ai/x", "git push origin `echo :sviluppo`"), mp.MOTIVO_CHIARO)

    def test_programma_non_scritto_per_intero(self):
        self.fermati(("$G push origin :sviluppo", "/usr/bin/g?t push origin :sviluppo", "${GIT:-git} push origin x",
                      "$(which git) push origin :sviluppo"), mp.MOTIVO_CHIARO)

    def test_gh_api_che_scrive(self):
        self.fermati(("gh api -X DELETE repos/a/b/git/refs/heads/$B",
                      "gh api --method PATCH \"repos/a/b/git/refs/heads/$(echo main)\"",
                      "gh api -X DELETE repos/{owner}/{repo}/git/refs/heads/{branch}",
                      "gh api repos/a/b/git/refs/heads/$B -F sha=x"), mp.MOTIVO_CHIARO)
        self.liberi(("gh api repos/a/b/git/refs/heads/$B", "gh api -X GET repos/a/b/branches/$B"))

    def test_impostazioni_con_variabile(self):
        self.fermati(("git config $K :sviluppo", "printf x >> .git/c?nfig",
                      "printf x >> .git/conf[i]g", "printf x >> \"$(git rev-parse --git-dir)/conf\"ig",
                      "echo x >> ~/.git{config,}", "echo x > \"$f\"", "cd \"$D\" && echo x >> config"), mp.MOTIVO_CHIARO)

    def test_file_camuffato_ma_leggibile(self):
        self.fermati(("printf x >> .git/con\"\"fig", "printf x >> .gi''t/config", "printf x >> .git/co\\nfig",
                      "printf x >> .git/\"config\""), mp.MOTIVO_TUTTI)

    def test_virgolette_che_non_si_chiudono(self):
        self.fermati(("git push origin :sviluppo 'resto", "echo \"x >> .git/config"))
        self.fermati(("g'it push origin :sviluppo", "env git push origin ai/x \"resto"), mp.MOTIVO_CHIARO)
        self.liberi(("echo 'non chiusa", "echo \"l'ordine"))

    def test_variabili_scritte_nel_comando_si_leggono(self):
        self.fermati(("D=.git/config; echo x >> $D", "D=.git; printf x >> $D/config", "export C=~/.gitconfig; echo x >> \"$C\""), mp.MOTIVO_TUTTI)
        self.liberi(("O=/tmp/fuori.txt; echo x > $O", "echo x > \"$TMPDIR/out.txt\""))


class TestK67AltriLinguaggi(Base):
    """K67: codice in riga che nomina un file di impostazioni di git (o i ganci)."""

    def test_codice_in_riga(self):
        self.fermati(("python3 -c \"open('.git/config','a').write('x')\"", "perl -e 'open(F, \">>.git/config\")'",
                      "ruby -e 'File.write(\".git/config\", \"x\")'",
                      "node -e \"require('fs').appendFileSync(process.env.HOME + '/.gitconfig', 'x')\"",
                      "osascript -e 'do shell script \"echo x >> ~/.gitconfig\"'",
                      "/usr/bin/python3 -c \"import os; os.remove('tools/git-hooks/pre-push')\"",
                      ".venv/bin/python -c \"open('.git/config.worktree','w')\"", "node --eval \"x('.git/config')\"",
                      "python3 - <<'FINE'\nopen('.git/config', 'a').write('x')\nFINE"))

    def test_codice_normale_libero(self):
        self.liberi(("python3 -c \"print(1)\"", "perl -e 'print 1'", "node -e \"console.log(1)\"",
                     "python3 - <<'FINE'\nprint(1)\nFINE", "git commit -F - <<'FINE'\nscrivere in .git/config\nFINE",
                     "python3 -m unittest tests.test_main_protetto_pr", "ruby -v"))


class TestK68Lucchetto(Base):
    """K68: il lucchetto di git non si salta e non si spegne da un comando."""

    def test_saltarlo_o_spegnerlo(self):
        self.fermati(("git push --no-verify origin ai/x", "git push --no-v origin ai/x", "git push --no-verif origin ai/x",
                      "git -c core.hooksPath=/dev/null push origin ai/x", "git config core.hooksPath x",
                      "git config --global core.hooksPath /dev/null", "git config --unset core.hooksPath",
                      "git config --remove-section core", "git --config-env=core.hooksPath=X push origin ai/x",
                      "rm tools/git-hooks/pre-push", "> .git/hooks/pre-push", "mv tools/git-hooks/pre-push /tmp/",
                      "chmod -x tools/git-hooks/pre-push", "cd tools/git-hooks && rm pre-push", "echo exit 0 > tools/git-hooks/pre-push",
                      "git rm tools/git-hooks/pre-push", "rm -rf .git/hooks", "cp /tmp/x .git/hooks/pre-push",
                      "cd .git && rm hooks/pre-push", "env git push --no-verify origin ai/x"), mp.MOTIVO_GANCI)

    def test_con_variabile_nel_percorso(self):
        self.fermati(("rm $H/pre-push", "rm tools/git-hook?/pre-push", "rm \"$X\""), mp.MOTIVO_CHIARO)

    def test_il_resto_passa(self):
        self.liberi(("git push origin ai/x", "cat tools/git-hooks/pre-push", "ls .git/hooks", "git config --get core.hooksPath",
                     "tools/install_git_hooks.sh", "cp tools/git-hooks/pre-push /tmp/x", "rm -rf /tmp/prova",
                     "git commit --no-verify -m x", "git push --verbose origin ai/x"))


class TestFormeMenoComuni(Base):
    """Forme meno comuni delle stesse famiglie: ogni strada della lettura pulita ha la sua prova."""

    def test_annidato_che_non_si_chiude_e_testo_in_ingresso(self):
        self.fermati(("git push origin $(echo :sviluppo", "echo $(git push origin :sviluppo",
                      "sh <<< 'git push origin :sviluppo'", "env --split-string='git push origin :sviluppo'"),
                     mp.MOTIVO_CANCELLA)

    def test_cartella_in_una_variabile_e_nome_di_un_gancio(self):
        self.fermati(('cd "$D" && rm pre-push',), mp.MOTIVO_CHIARO)

    def test_codice_in_riga_con_uguale(self):
        self.fermati(("""node --eval="require('fs').appendFileSync('.git/config','x')\"""",), mp.MOTIVO_TUTTI)

    def test_altri_comandi_che_scrivono_i_ganci(self):
        self.fermati(("truncate -s 0 tools/git-hooks/pre-push", "dd if=/dev/null of=tools/git-hooks/pre-push",
                      "sed -i '' s/a/b/ tools/git-hooks/pre-push"), mp.MOTIVO_GANCI)

    def test_gh_api_con_il_metodo_attaccato_o_da_xargs(self):
        self.fermati(("gh api -XDELETE repos/{owner}/{repo}/git/refs/heads/$B",
                      "gh api --method=DELETE repos/{owner}/{repo}/git/refs/heads/$B",
                      "echo x | xargs gh api -X DELETE"), mp.MOTIVO_CHIARO)

    def test_variabili_delle_impostazioni_dentro_un_blocco(self):
        self.fermati(("(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push GIT_CONFIG_VALUE_0=:sviluppo "
                      "git push origin)", "if true; then GIT_CONFIG_GLOBAL=/tmp/x git push origin; fi",
                      "(GIT_CONFIG_GLOBAL=/tmp/x git push origin ai/x)",
                      "git status&GIT_CONFIG_GLOBAL=/tmp/x git push origin ai/x"),
                     mp.MOTIVO_TUTTI)


class TestComandiNormali(Base):
    def test_almeno_trenta_comandi_normali_passano(self):
        self.assertGreaterEqual(len(COMANDI_NORMALI), 30)
        self.liberi(COMANDI_NORMALI)

    def test_da_evento_vede_i_comandi_camuffati(self):
        for c in ("GIT push origin :sviluppo", "g''it push origin :sviluppo", "$G push origin :sviluppo",
                  "/usr/bin/g?t push origin :sviluppo", "rm tools/git-hooks/pre-push"):
            with self.subTest(c):
                risultato = mp.da_evento({"tool_input": {"command": c}, "cwd": "."})
                self.assertEqual(risultato and risultato[0], "blocca", c)
        self.assertIsNone(mp.da_evento({"tool_input": {"command": "ls -la"}, "cwd": "."}))


def _git(cartella, *args, env=None):
    return subprocess.run(["git", *args], cwd=str(cartella), capture_output=True, text=True, check=False, env=env)


class GitVero(unittest.TestCase):
    """Su un archivio finto, con git vero e una cartella casa finta: le forme fanno davvero il danno."""

    lucchetto = False  # vero: il lucchetto di git è acceso nell'archivio, come fa tools/install_git_hooks.sh

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.casa = self.base / "casa"
        self.casa.mkdir()
        tolte = {k for k in os.environ if k.startswith("GIT_") or k == "XDG_CONFIG_HOME"}
        self.env = {**{k: v for k, v in os.environ.items() if k not in tolte}, "HOME": str(self.casa),
                    "XDG_CONFIG_HOME": str(self.casa / ".config"), "GIT_CONFIG_NOSYSTEM": "1"}

    def archivio(self, nome):
        (self.casa / ".gitconfig").unlink(missing_ok=True)
        origine, lavoro = self.base / f"{nome}.git", self.base / nome
        _git(self.base, "init", "-q", "--bare", "-b", "main", str(origine), env=self.env)
        _git(self.base, "init", "-q", "-b", "main", str(lavoro), env=self.env)
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(lavoro, "config", chiave, valore, env=self.env)
        _git(lavoro, "remote", "add", "origin", str(origine), env=self.env)
        _git(lavoro, "commit", "-q", "--allow-empty", "-m", "primo", env=self.env)
        for ramo in ("main", "sviluppo", "riposo"):
            _git(lavoro, "push", "-q", "origin", f"HEAD:refs/heads/{ramo}", env=self.env)
        _git(origine, "symbolic-ref", "HEAD", "refs/heads/riposo", env=self.env)
        _git(lavoro, "checkout", "-q", "-b", "ai/x", env=self.env)
        if self.lucchetto:
            _git(lavoro, "config", "core.hooksPath", str(LUCCHETTO), env=self.env)
        return origine, lavoro

    def c_e_sviluppo(self, origine):
        return "sviluppo" in _git(origine, "branch", "--list", "sviluppo", env=self.env).stdout

    def lancia(self, comando, lavoro):
        subprocess.run(comando, shell=True, cwd=str(lavoro), capture_output=True, text=True, check=False,
                       env=self.env, timeout=60)

    def sviluppo_sparisce(self, nome, comando):
        """Lancia `comando` senza guardiano: vero se `sviluppo` non c'è più sull'origine."""
        origine, lavoro = self.archivio(nome)
        self.lancia(comando, lavoro)
        return not self.c_e_sviluppo(origine)

    def gancio(self, comando, cartella):
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": comando},
                  "cwd": str(cartella)}
        return subprocess.run([sys.executable, str(GANCIO)], input=json.dumps(evento), capture_output=True,
                              text=True, timeout=30, check=False, env=self.env)

    def con_il_gancio(self, nome, comando):
        """Il gancio vero, come lo lancia Claude Code; il comando parte solo se il gancio lo lascia passare."""
        origine, lavoro = self.archivio(nome)
        uscita = self.gancio(comando, lavoro).returncode
        if uscita == 0:
            self.lancia(comando, lavoro)
        return uscita, self.c_e_sviluppo(origine)

    def controlla(self, forme, prefisso):
        for i, c in enumerate(forme):
            with self.subTest(c):
                self.assertTrue(self.sviluppo_sparisce(f"{prefisso}{i}", c), f"senza guardiano dovrebbe sparire: {c}")
                uscita, c_e_ancora = self.con_il_gancio(f"{prefisso}g{i}", c)
                self.assertEqual(uscita, 2, c)
                self.assertTrue(c_e_ancora, c)

    def test_k66_impostazioni_fuori_dal_progetto(self):
        self.controlla((f"{CANCELLA_SVILUPPO} >> ~/.gitconfig && git push origin",
                        f"{CANCELLA_SVILUPPO} >> \"$HOME/.gitconfig\" && git push origin",
                        f"git config extensions.worktreeConfig true && {CANCELLA_SVILUPPO} >> .git/config.worktree"
                        " && git push origin"), "k66")

    def test_k67_cinque_forme_camuffate(self):
        python = f"{sys.executable} -c \"open('.git/config','a').write('[remote \\\"origin\\\"]\\n\\tpush = :sviluppo\\n')\""
        self.controlla(("env git push origin :sviluppo", "B=sviluppo; git push origin :$B",
                        "sh -c 'git push origin --delete sviluppo'", "git push origin --delete sviluppo>/dev/null",
                        f"{CANCELLA_SVILUPPO} >> .git/con\"\"fig && git push origin", f"{python} && git push origin"), "k67")

    def test_k68_saltare_il_lucchetto(self):
        """Il lucchetto acceso ferma la cancellazione; con --no-verify o core.hooksPath cambiato no: il guardiano sì."""
        self.lucchetto = True
        self.assertFalse(self.sviluppo_sparisce("k68a", "git push origin :sviluppo"))
        self.controlla(("git push --no-verify origin :sviluppo", "git -c core.hooksPath=/dev/null push origin :sviluppo"),
                       "k68")

    def test_i_comandi_normali_funzionano(self):
        _, lavoro = self.archivio("n")
        uscita = self.gancio("git push -u origin ai/x", lavoro)
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        self.assertEqual(_git(lavoro, "push", "-q", "-u", "origin", "ai/x", env=self.env).returncode, 0)


if __name__ == "__main__":
    unittest.main()
