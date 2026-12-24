"""Ordine G57 (sessione L283): il lucchetto dei rami non si rimette a una versione vecchia, e sul Mac il suo nome scritto
con le maiuscole è lo stesso file.

Le prove sono divise per controllo: togliendone uno, diventa rossa la sua classe.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

GUARDIANO = Path(mp.__file__).resolve()
PROGETTO = GUARDIANO.parent.parent.parent
GANCIO = "tools/git-hooks/pre-push"


class Base(unittest.TestCase):
    def fermati(self, comandi, *motivi):
        for c in comandi:
            with self.subTest(c):
                risultato = mp.decidi(c, "ai/x")
                self.assertTrue(risultato and risultato[0] == "blocca", c)
                if motivi:
                    detto = risultato[1].removesuffix(mp.NOTA_VALORI).removesuffix(mp.NOTA_DAVANTI)
                    self.assertIn(detto, motivi, c)

    def liberi(self, comandi):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, "ai/x"), c)


class TestGitRimetteIlLucchetto(Base):
    """git rimette la versione di un altro commit, o quella di prima, con il lucchetto scritto per nome."""

    def test_checkout(self):
        self.fermati((f"git checkout HEAD~1 -- {GANCIO}", f"git checkout abc123 {GANCIO}", f"git checkout -- {GANCIO}",
                      f"git checkout {GANCIO}", f"git checkout -f HEAD~1 -- docs/a.md {GANCIO}", "git checkout HEAD -- tools/git-hooks",
                      f"git CHECKOUT HEAD~1 -- {GANCIO}", f"env git checkout HEAD~1 -- {GANCIO}",
                      f"bash -c 'git checkout HEAD~1 -- {GANCIO}'", f"F={GANCIO}; git checkout HEAD~1 -- $F"),
                     mp.MOTIVO_GANCI_VECCHI)

    def test_restore_e_reset(self):
        self.fermati((f"git restore --source=HEAD~1 {GANCIO}", f"git restore -s HEAD~1 {GANCIO}", f"git restore {GANCIO}",
                      f"git reset HEAD~1 -- {GANCIO}", f"git reset {GANCIO}"), mp.MOTIVO_GANCI_VECCHI)

    def test_gli_altri_comandi_di_git(self):
        self.fermati((f"git stash push -- {GANCIO}", f"git apply /tmp/p --include={GANCIO}", "git apply --directory=tools/git-hooks /tmp/p",
                      "cd tools && git apply --directory=git-hooks /tmp/p", "cd tools && git update-index --cacheinfo 100755,abc,git-hooks/pre-push",
                      f"git checkout-index -f {GANCIO}", f"git update-index --cacheinfo 100755,abc,{GANCIO}",
                      f"git update-index --skip-worktree {GANCIO}", f"git merge-file {GANCIO} a b", "git worktree add tools/git-hooks HEAD~1",
                      f"git co HEAD~1 -- {GANCIO}", f"git difftool -x 'cp /tmp/x' HEAD~1 -- {GANCIO}"), mp.MOTIVO_GANCI_VECCHI)

    def test_i_segni_davanti_al_percorso(self):
        self.fermati((f"git checkout HEAD~1 -- ':/{GANCIO}'", "git checkout HEAD~1 -- ':(top,icase)TOOLS/GIT-HOOKS/PRE-PUSH'",
                      "git checkout -- ':(top)git-hooks/pre-push'", "git checkout -- 'tools/git\\-hooks/pre-push'"),
                     mp.MOTIVO_GANCI_VECCHI)
        self.liberi(("git stash push -- docs ':!tools/git-hooks'", "git stash push -- docs ':(exclude)tools/git-hooks'",
                     "git checkout HEAD~1 -- docs ':!tools/git-hooks'"))


class TestDaUnaCartella(Base):
    """Il lucchetto è nella cartella dove lavora git: `cd`, `-C`, `--work-tree`, `GIT_WORK_TREE`."""

    def test_dentro_la_cartella(self):
        self.fermati(("cd tools/git-hooks && git checkout HEAD~1 -- pre-push", "git -C tools/git-hooks checkout HEAD~1 -- pre-push",
                      "cd tools/git-hooks && git -C . restore .", "git --work-tree=tools/git-hooks checkout HEAD~1 -- pre-push",
                      "git --work-tree tools/git-hooks checkout HEAD~1 -- pre-push", "cd tools/git-hooks && git apply /tmp/p",
                      "GIT_WORK_TREE=tools/git-hooks git checkout HEAD~1 -- pre-push"), mp.MOTIVO_GANCI_VECCHI)

    def test_cartella_che_non_si_sa(self):
        self.fermati(('cd "$D" && git restore pre-push', 'cd "$D" && git restore PRE-PUSH', 'git -C "$D" checkout HEAD~1 -- pre-push'), mp.MOTIVO_GANCI_VECCHI)

    def test_fuori_dalla_cartella(self):
        self.liberi(("cd tools/git-hooks && git -C ../../docs checkout HEAD~1 -- a.md", "cd tools/git-hooks && git log -3",
                     "cd tools/git-hooks && ls", "cd tools/git-hooks && git worktree list", "cd tools/git-hooks; git status",
                     'cd "$D" && git submodule update --init', 'git -C "$D" checkout origin/sviluppo -- docs/x.md'))


class TestPercorsoCheLoContiene(Base):
    """Da un altro commit: una cartella che contiene il lucchetto, o un percorso che non si sa leggere."""

    def test_tutto_il_progetto_o_tools(self):
        self.fermati(("git checkout HEAD~1 -- .", "git checkout HEAD~1 tools", "git CHECKOUT HEAD~1 tools", "git checkout HEAD~1 -- docs/../TOOLS/", "git checkout HEAD~1 -- :/",
                      "git restore -s HEAD~1 .", "git restore -Ws HEAD~1 tools", "git restore --sour=HEAD~1 -- ..", "git reset HEAD~1 -- tools",
                      "git checkout HEAD~1 -- ':!docs'", "git restore -s HEAD~1 ':!docs'", 'git checkout HEAD~1 -- "$PWD/tools/"', "git restore -s HEAD~1 $PWD/TOOLS",
                      f"git checkout HEAD~1 -- {PROGETTO}", f"git checkout HEAD~1 -- {PROGETTO}/tools"), mp.MOTIVO_GANCI_VECCHI)

    def test_percorso_che_non_si_sa(self):
        self.fermati(("git checkout HEAD~1 -- $F", "git restore -s HEAD~1 'tools/*'", "git checkout HEAD~1 -- '*PRE-PUSH'",
                      "git checkout HEAD~1 --pathspec-from-file=/tmp/l", "git restore -s HEAD~1 --pathspec-from-file /tmp/l",
                      "ls | xargs git checkout HEAD~1 --", "ls | xargs git checkout", "ls | xargs git restore -s HEAD~1"), mp.MOTIVO_CHIARO)

    def test_cartella_scritta_a_meta(self):
        """G57c: il nome della cartella ha un segno jolly, o ci si arriva da un'altra cartella."""
        self.fermati(("git checkout HEAD~1 -- tool?", "git checkout HEAD~1 -- [t]ools", "git checkout HEAD~1 -- */", "git restore -s HEAD~1 'TOOL?'",
                      "cd tools && git checkout HEAD~1 -- g*", "git -C tools checkout HEAD~1 -- 'g*'", "git -C tools restore -s HEAD~1 'g*'",
                      "cd docs && git checkout HEAD~1 -- ../t*", "git checkout HEAD~1 -- docs/../t*", "git checkout HEAD~1 -- '*/g*/'",
                      'git checkout HEAD~1 -- "$D/../tools"', f"git checkout HEAD~1 -- '{PROGETTO}/t*'", f"git checkout HEAD~1 -- '{PROGETTO}/tools/g*'"),
                     mp.MOTIVO_GANCI_VECCHI, mp.MOTIVO_CHIARO)
        self.liberi(("git checkout HEAD~1 -- 'd*'", "git checkout HEAD~1 -- '*.md'", "git checkout HEAD~1 -- tools/h*", "git checkout HEAD~1 -- 'docs/t*'",
                     "git checkout HEAD~1 -- docs/*/", f"git checkout HEAD~1 -- '{PROGETTO}/docs/t*'", 'git checkout HEAD~1 -- "$D/x.py"'))

    def test_da_oggi_o_da_un_altra_parte_libero(self):
        self.liberi(("git checkout .", "git checkout HEAD -- .", "git checkout @ -- tools", "git restore --staged tools", 'git checkout -- "$f"',
                     "git reset HEAD -- .", "git reset --hard HEAD~1", "git checkout HEAD~1 -- tools/x.py", f"git checkout HEAD~1 -- {PROGETTO}/docs",
                     "git checkout origin/sviluppo -- 'tests/*.py'", "git checkout --theirs .", "ls | xargs git checkout --"))

    def test_rami_liberi(self):
        self.liberi(('git checkout "$ramo"', "git checkout -b ai/x HEAD~1", 'git checkout -B "$x" origin/sviluppo', "git checkout ai/x", "git checkout",
                     "echo HEAD | xargs git reset --hard", 'echo HEAD | xargs git checkout -b ai/x'))

    def test_impostazioni_lette_libere(self):
        self.liberi(('if [[ "$(git -C "$1" config --get core.hooksPath 2>/dev/null)" != "tools/git-hooks" ]]; then',
                     'test "$X" != tools/git-hooks', "git config user.cartella tools/git-hooks", f"git LOG -- {GANCIO}"))
        self.fermati((f"git config --file {GANCIO} a.b c",), mp.MOTIVO_GANCI_VECCHI)


class TestGitScriveUnFile(Base):
    """git scrive quello che stampa nel file detto da un'opzione."""

    def test_uscita(self):
        self.fermati((f"git show HEAD~1:{GANCIO} --output={GANCIO}", f"git diff HEAD~1 --output {GANCIO}", f"git archive HEAD~1 -o {GANCIO}",
                      "git format-patch -o tools/git-hooks HEAD~1", f"git show HEAD~1:{GANCIO} > {GANCIO}",
                      f"git show HEAD~1:{GANCIO} > TOOLS/git-hooks/pre-push"), mp.MOTIVO_GANCI)
        self.fermati(("git diff --output=.git/config",), mp.MOTIVO_TUTTI)

    def test_leggere_e_salvare_resta_libero(self):
        self.liberi((f"git show HEAD~1:{GANCIO}", f"git show HEAD~1:{GANCIO} > /tmp/x", f"git diff HEAD~1 -- {GANCIO}", f"git log -p -- {GANCIO}",
                     f"git add {GANCIO}", f"git commit -m 'tocca {GANCIO}'", f"git blame {GANCIO}", f"git ls-files -o {GANCIO}", "git switch -c ai/git-hooks",
                     "git diff --output=/tmp/x", 'git diff --output="$f"', f"git archive -o /tmp/x.tar HEAD {GANCIO}"))


class TestPezziAttaccati(Base):
    """Tanti pezzi che non si sanno leggere, uno attaccato all'altro: il giudizio è lo stesso e arriva subito."""

    def test_stesso_giudizio(self):
        for percorso, regola in (("$D/config", ".{0}.*/config"), ("c?nfig", "c.{1}nfig"), ("$A$B*x", ".{0}.*x"), ("a[bc]?*", "a.{2}.*"), ("a.b", "a\\.b")):
            with self.subTest(percorso):
                self.assertEqual(mp._come_regex(percorso), regola)

    def test_arriva_subito(self):
        self.liberi(("git checkout HEAD~1 -- " + "$A" * 6000 + "/x", "rm " + "$A*?" * 40 + "/x"))
        self.fermati(("git checkout HEAD~1 -- " + "$A" * 6000, "rm tools/" + "?" * 9 + "/pre-push"), mp.MOTIVO_CHIARO)


class TestAltriProgrammi(Base):
    """`patch` e gli altri programmi che scrivono il file che si nomina."""

    def test_patch(self):
        self.fermati((f"patch {GANCIO} /tmp/p", f"patch {GANCIO} < /tmp/p", f"patch -p 1 -i /tmp/p {GANCIO}", f"patch -o {GANCIO} a /tmp/p",
                      "patch -d tools/git-hooks -i /tmp/p", "cd tools/git-hooks && patch -i /tmp/p", f"nice gpatch {GANCIO} /tmp/p",
                      f"zz patch {GANCIO} /tmp/p"), mp.MOTIVO_GANCI, mp.MOTIVO_LUCCHETTO_TESTO)
        self.fermati(("patch $F /tmp/p",), mp.MOTIVO_CHIARO)
        self.liberi(("patch -p1 < /tmp/p", 'patch -p1 -i "$p"', 'patch -d "$wt" -p1 -i /tmp/p', "patch tools/x.py /tmp/p", 'patch tools/x.py "$p"'))

    def test_uscita_in_un_opzione(self):
        self.fermati((f"sort -o {GANCIO} /tmp/x", f"sort /tmp/x --output={GANCIO}", f"curl -sSLo {GANCIO} http://x", f"wget -O {GANCIO} http://x",
                      "cp -t tools/git-hooks /tmp/pre-push", "mv --target-directory=tools/git-hooks /tmp/pre-push",
                      "tar -C TOOLS/GIT-HOOKS -xf /tmp/x.tar"), mp.MOTIVO_GANCI)
        self.fermati(("curl -o $D/git-hooks/pre-push http://x",), mp.MOTIVO_GANCI, mp.MOTIVO_CHIARO)
        self.liberi((f"sort -o /tmp/x {GANCIO}", 'curl -sL -o "$out" http://x', 'tar xzf /tmp/x.tgz -C "$tmp"', "cp -t /tmp/x a"))

    def test_programmi_che_cambiano_il_file(self):
        self.fermati((f"ed {GANCIO}", f"vim -es -c wq {GANCIO}", f"unzip -o /tmp/x.zip {GANCIO}", f"tar xf /tmp/x.tar {GANCIO}",
                      f"tar -v -xf /tmp/x.tar {GANCIO}", f"tar --extract -f /tmp/x.tar {GANCIO}", f"ruby -i -pe x {GANCIO}",
                      "cd tools/git-hooks && curl -O http://x/pre-push"), mp.MOTIVO_GANCI)
        self.liberi((f"tar cf /tmp/x.tar {GANCIO}", "vim tools/x.py", "apt-get install -y patch vim unzip"))

    def test_una_cartella_vecchia_dentro_tools(self):
        self.fermati(("cp -r /tmp/v/git-hooks tools/", "cp -r /tmp/v/GIT-HOOKS/ tools", "mv /tmp/v/git-hooks tools", "rsync -a /tmp/v/git-hooks ./tools"), mp.MOTIVO_GANCI)
        self.liberi(("cp -r tools/git-hooks /tmp/x", "cp a.py tools/", "cp a b", "mv"))


class TestMaiuscole(Base):
    """Sul Mac le maiuscole non contano: è lo stesso file."""

    def test_i_file_dei_ganci(self):
        self.fermati(("echo > TOOLS/GIT-HOOKS/pre-push", "echo > tools/Git-Hooks/pre-push", "rm TOOLS/GIT-HOOKS/PRE-PUSH", "echo > .GIT/HOOKS/pre-push",
                      "cd TOOLS/GIT-HOOKS && rm PRE-PUSH", "cd .git && rm Hooks/pre-push", "sed -i s/a/b/ Tools/git-hooks/pre-push",
                      "echo > tools/git-hook\u017f/pre-push"), mp.MOTIVO_GANCI)

    def test_con_un_pezzo_che_non_si_sa(self):
        self.fermati(("echo > tools/GIT-*/pre-push", "rm $D/PRE-PUSH", "rm -rf $PWD/tools/git-hooks", "cp -r /tmp/v/git-hooks $PWD/tools", 'cd "$D" && rm PRE-PUSH'), mp.MOTIVO_CHIARO)

    def test_le_impostazioni(self):
        self.fermati(("echo x > .git/CONFIG", "echo x > ~/.GITCONFIG", "cd .git && echo x > Config"), mp.MOTIVO_TUTTI)

    def test_leggere_resta_libero(self):
        self.liberi(("cat TOOLS/GIT-HOOKS/pre-push", "ls Tools/Git-Hooks", "echo x > TOOLS/x.txt"))


class TestGitVero(unittest.TestCase):
    """Con git vero: senza guardiano il lucchetto torna vecchio, e il guardiano, lanciato come programma, ferma il comando."""

    def test_rimette_davvero_ed_e_fermato(self):
        with tempfile.TemporaryDirectory() as cartella:
            gancio = Path(cartella, GANCIO)
            gancio.parent.mkdir(parents=True)

            def git(*argomenti):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *argomenti],
                               cwd=cartella, check=True, capture_output=True)

            git("init", "-q", "-b", "ai/x")
            for testo in ("vecchio", "nuovo"):
                gancio.write_text(testo)
                git("add", ".")
                git("commit", "-qm", testo)
            for comando in (f"git checkout HEAD~1 -- {GANCIO}", f"git restore --source=HEAD~1 {GANCIO}", "git checkout HEAD~1 -- .",
                            f"git show HEAD~1:{GANCIO} > {GANCIO}"):
                with self.subTest(comando):
                    git("reset", "-q", "--hard")
                    self.assertEqual(gancio.read_text(), "nuovo")
                    subprocess.run(["sh", "-c", comando], cwd=cartella, check=True, capture_output=True)
                    self.assertEqual(gancio.read_text(), "vecchio")
                    evento = {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": cartella}
                    esito = subprocess.run([sys.executable, str(GUARDIANO)], input=json.dumps(evento), capture_output=True, text=True)
                    self.assertEqual(esito.returncode, 2, esito.stderr)
                    self.assertIn("lucchetto", esito.stderr)


if __name__ == "__main__":
    unittest.main()
