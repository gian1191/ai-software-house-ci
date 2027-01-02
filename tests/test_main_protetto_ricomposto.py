"""Ordine G82 (sessione L304): il guardiano dei rami principali riconosce il comando anche quando il suo nome è
scritto a pezzi che la shell ricompone (graffe e caratteri jolly), nel nome del programma o in quello del
sottocomando di git.

Le forme della nota della sessione L304 sui tre rami di partenza, le stesse forme dentro un altro comando che le fa
partire (la rete di sicurezza), i comandi di tutti i giorni con graffe e caratteri jolly (che restano liberi) e, in
fondo, la prova con la shell vera: con un comando innocuo (`git version`) si vede che la shell ricompone davvero il
nome. Nessun invio vero.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

P = "pu" + "sh"  # il nome del sottocomando di invio, a pezzi anche qui
RAMI = ("ai/x", "main", "sviluppo")
SOTTO = (mp.MOTIVO_GIT_SENZA_NOME,)
NOME = (mp.MOTIVO_CHIARO,)


class Base(unittest.TestCase):
    def fermati(self, comandi, motivi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    self.assertIn(risposta[1], motivi, c)

    def liberi(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, ramo), c)


class TestLeFormeDellaNota(Base):
    def test_sottocomando_di_git_scritto_con_le_graffe(self):
        self.fermati((f"git {{{P},}} origin HEAD:main", f"git {{{P},origin}} HEAD:main",
                      f"git pu{{sh,}} origin HEAD:main", f"git -C . {{{P},}} origin HEAD:main",
                      f"cd .. && git {{{P},}} origin HEAD:main", f"git '{{{P},}}' origin HEAD:main",
                      f"git {{{P},}} origin :sviluppo", "git {config,} core.hooksPath x",
                      f"git -C {{.,{P}}} origin HEAD:main", f"git --git-dir {{.git,{P}}} origin HEAD:main",
                      f"git {{--no-pager,{P}}} origin HEAD:main"), SOTTO)

    def test_sottocomando_di_git_scritto_con_i_caratteri_jolly(self):
        self.fermati((f"git pus? origin HEAD:main", f"git pus[h] origin HEAD:main", f"git pu* origin HEAD:main"),
                     SOTTO)

    def test_nome_del_programma_con_le_graffe(self):
        self.fermati((f"{{git,{P}}} origin HEAD:main", f"{{GIT,{P}}} origin HEAD:main",
                      f"/usr/bin/{{git,{P}}} origin HEAD:main", f"{{git,{P},origin,HEAD:main}}",
                      "{gh,pr} merge 1", "{gh,api} -X DELETE repos/o/r/git/refs/heads/main",
                      "{git,config} remote.origin.push :main", f"g{{i,}}t {{{P},}} origin HEAD:main",
                      f"{{env,git,{P}}} origin HEAD:main", f"{{x,{{git,{P}}}}} origin HEAD:main"), NOME)

    def test_nome_del_programma_ricomposto_con_un_file_preparato(self):
        # `[g]it` trova il file `git` nella cartella e la shell cerca quel nome nel PATH: è git
        self.fermati((f"[g]it {{{P},}} origin HEAD:main", f"gi? {{{P},}} origin HEAD:main",
                      f"g* {{{P},}} origin HEAD:main", f"{{[g]it,{P}}} origin HEAD:main"), NOME)

    def test_graffe_che_non_si_sanno_leggere(self):
        # una sequenza (`{g..g}` dà `g`) o troppe parole: nel dubbio fermo
        self.fermati((f"{{g..g}}it {{{P},}} origin HEAD:main", "{a,b}" * 9 + " origin HEAD:main"), NOME)


class TestDentroUnAltroComando(Base):
    def test_le_forme_dentro_una_shell_o_un_interprete(self):
        for forma in (f"git {{{P},}} origin HEAD:main", f"{{git,{P}}} origin HEAD:main"):
            self.fermati((f"sh -c '{forma}'", f"bash -c \"{forma}\"", f"eval '{forma}'", f"watch {forma}",
                          f"echo '{forma}' > p.sh && bash p.sh", f"echo '{forma}' | bash",
                          f"git rebase --exec '{forma}' HEAD~1"), (*SOTTO, *NOME, mp.MOTIVO_RETE, mp.MOTIVO_MAIN))

    def test_le_forme_dentro_un_codice_in_riga(self):
        # qui le vede solo la rete di sicurezza, prima di togliere le graffe
        self.fermati((f"python3 -c \"import os; os.system('git {{{P},}} origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('{{git,{P}}} origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('git -C {{.,{P}}} origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('[g]it {{{P},}} origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('{{GIT,{P}}} origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('/usr/bin/{{git,{P}}} origin HEAD:main')\"",
                      f"script -q /dev/null git {{{P},}} origin HEAD:main"), NOME)


class TestITuttiIGiorni(Base):
    def test_graffe_e_caratteri_jolly_negli_argomenti_restano_liberi(self):
        self.liberi(("git add *.py", "git add tools/{a,b}.py", "git ls-files '*.py'", "git show HEAD:{a,b}",
                     "ls {a,b}", "echo {a,b} && git status", "git diff HEAD~1 -- 'tools/*'",
                     "git log --format='%h {x}' -1", "git grep -n 'a[bc]' -- '*.md'", "grep -n git *.md",
                     "grep -l git tests/*.py", "git checkout -- tools/*.py",
                     "for f in tests/test_*.py; do git add $f; done", "python3 -m pytest tests/test_main_*.py -q",
                     "scripts/*.sh", "tools/{a,b}.py", "sh -c 'git'", "sh -c 'git status'",
                     "{ git status; git log -1; }", "{echo,ciao}", "ls -d {a,b}* && git status",
                     "sh -c 'ls {a,b} && git log -1'", "git -C work/x log -1"))

    def test_commit_ricomposto_libero_solo_nel_ramo_di_lavoro(self):
        self.fermati(("git {commit,} -m x",), SOTTO, rami=("main", "sviluppo"))


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "servono bash e git")
class TestLaShellRicomponeDavvero(unittest.TestCase):
    """Con un comando innocuo (`git version`): la shell ricompone il nome e git lo esegue."""

    def _bash(self, cartella, testo):
        fuori = subprocess.run(["bash", "-c", testo], cwd=cartella, capture_output=True, text=True, timeout=30,
                               env={**os.environ, "LC_ALL": "C"})
        return fuori.stdout + fuori.stderr

    def test_le_graffe_e_i_caratteri_jolly_ricompongono_il_nome(self):
        with tempfile.TemporaryDirectory() as finta:
            for nome in ("version", "git"):  # file preparati, per i caratteri jolly
                Path(finta, nome).write_text("")
            for testo in ("git {version,}", "git ver{sion,}", "{git,version}", "git versio?", "git versio[n]",
                          "git -C {.,version}", "[g]it {version,}"):
                with self.subTest(testo):
                    self.assertIn("git version", self._bash(finta, testo))
        self.assertIsNotNone(mp.decidi("git {config,} core.hooksPath x", "ai/x"))
        self.assertIsNotNone(mp.decidi("{git,config} core.hooksPath x", "ai/x"))


B = "`"  # l'apice inverso, scritto a parte per leggere meglio le forme
# G82 bis: il nome del sottocomando con, in mezzo alla parola, un pezzo che la shell fa sparire o riempie
TABELLA = {
    "vuoti e pieni": (f"git pu{B}{B}sh origin HEAD:main", "git pu$()sh origin HEAD:main",
                      "git pu$(true)sh origin HEAD:main"),
    "con dentro un pezzo del nome": ("git p$(echo us)h origin HEAD:main", f"git p{B}echo us{B}h origin HEAD:main"),
    "variabili in mezzo": ('git pu"$Z"sh origin HEAD:main', "git pu$Z'sh' origin HEAD:main",
                           "git pus$@h origin HEAD:main", "git pu$!sh origin HEAD:main", "git pu$1sh origin HEAD:main"),
    "variabili con le graffe": ("git pu${Z}sh origin HEAD:main", "git pu${1}sh origin HEAD:main",
                                "git pu${Z:-}sh origin HEAD:main", "git pu$*sh origin HEAD:main"),
    "forzare e cancellare": (f"git pu{B}{B}sh --force origin ai/x", "git pu$()sh origin --delete sviluppo",
                             f"git pu{B}{B}sh origin :main"),
    "impostazioni e rami": (f"git con{B}{B}fig core.hooksPath /tmp/x", f"git update-r{B}{B}ef refs/heads/main HEAD",
                            f"git bra{B}{B}nch -f main HEAD"),
    "gh": (f"gh pr mer{B}{B}ge 5 --merge", f"gh p{B}{B}r merge 5 --merge",
           f"gh a{B}{B}pi -X DELETE repos/o/r/git/refs/heads/main"),
}
COMMIT = f"git com{B}{B}mit -m x --no-verify"  # in chiaro è fermo solo sul ramo main e sviluppo
SOTTO_O_CHIARO = (*SOTTO, *NOME)


class TestDollaroEApiciInversiNelSottocomando(Base):
    """G82 bis: ogni riga della tabella della nota, sui tre rami."""

    def test_ogni_riga_della_tabella(self):
        for riga, forme in TABELLA.items():
            with self.subTest(riga=riga):
                self.fermati(forme, SOTTO)

    def test_commit_con_il_nome_a_pezzi(self):
        self.fermati((COMMIT,), SOTTO, rami=("main", "sviluppo"))

    def test_gh_con_le_opzioni_prima_del_sottocomando(self):
        # `-R` ha un valore: il sottocomando è la parola dopo; il nome di un'opzione non deve cambiare
        self.fermati((f"gh pr -R o/r mer{B}{B}ge 5 --merge", f"gh pr --repo=o/r mer$()ge 5",
                      f"gh pr --re{B}{B}po o/r merge 5", f"gh p{{r,}} merge 5", f"GH pr mer{B}{B}ge 5"), SOTTO)

    def test_gh_con_il_segno_all_inizio_della_parola(self):
        # per git lo ferma già un'altra regola; per gh no: `gh pr $(echo merge) 5` è `gh pr merge 5`
        self.fermati(("gh pr $(echo merge) 5", "gh $(echo pr) merge 5", f"gh pr {B}echo merge{B} 5",
                      "gh $X merge 5", "gh pr $X 5", "gh $X"), SOTTO)
        self.fermati(("python3 -c \"import os; os.system('gh pr $X 5')\"",), NOME)

    def test_nome_di_un_opzione_di_git_con_una_variabile(self):
        # git non accetta un valore attaccato (`-C.` è sconosciuto): `-C$X` con X=' . push' diventa `-C . push`
        self.fermati(("git -C$X origin HEAD:main", "git --no-pager$X origin HEAD:main",
                      f"git --no-pag{B}{B}er pu{B}{B}sh origin HEAD:main"), SOTTO)


class TestDollaroEApiciInversiDentroUnAltroComando(Base):
    """G82 bis: le stesse righe dentro un comando che le fa partire; dentro il codice in riga e `script` le vede solo
    la rete di sicurezza."""

    def test_dentro_una_shell(self):
        for forma in (f"git pu{B}{B}sh origin HEAD:main", "git pu$1sh origin HEAD:main",
                      f"gh pr mer{B}{B}ge 5 --merge"):
            self.fermati((f"sh -c '{forma}'", f"eval '{forma}'", f"echo '{forma}' | bash",
                          f"echo '{forma}' > p.sh && bash p.sh", f"git rebase --exec '{forma}' HEAD~1"),
                         (*SOTTO_O_CHIARO, mp.MOTIVO_RETE, mp.MOTIVO_RETE_MAIN, mp.MOTIVO_MAIN))

    def test_solo_la_rete_di_sicurezza(self):
        forme = [f for forme in TABELLA.values() for f in forme]
        # (in un codice in riga il nome del lucchetto lo ferma già un'altra regola: lì quella forma non serve)
        self.fermati([f"python3 -c \"import os; os.system('{f}')\"" for f in forme if "'" not in f and "hooks" not in f]
                     + [f"script -q /dev/null {f}" for f in forme], NOME)

    def test_la_rete_vede_anche_le_opzioni_e_i_gruppi_di_gh(self):
        self.fermati(("python3 -c \"import os; os.system('git -C$X origin HEAD:main')\"",
                      f"python3 -c \"import os; os.system('gh pr -R o/r mer{B}{B}ge 5')\"",
                      f"python3 -c \"import os; os.system('gh pr --re{B}{B}po o/r merge 5')\""), NOME)


class TestIValoriConUnaVariabileRestanoLiberi(Base):
    """G82 bis, punto 2: conta la parola del sottocomando, non il valore di un'opzione.
    G85: il valore resta libero solo fra virgolette doppie; senza, la shell lo spezza e il guardiano si ferma."""

    def test_valori_delle_opzioni_di_git(self):
        comandi = ('git -C "$DIR" status', 'git -C "${DIR}" status', 'git -C "$DIR" log -1', 'git -C "${DIR}" log -1',
                   'git -C "$(pwd)" status', f'git -C "{B}pwd{B}" status', 'git -c user.name="$N" commit -m x',
                   'git --git-dir="$G" status', 'git --git-dir="${G}" status', 'git -c core.pager=cat log -1',
                   'git commit -m "$MSG"', 'git log -1 --format=%h', "git -C \"$HOME/x\" fetch origin")
        self.liberi(comandi)
        self.liberi((f"bash -c '{c}'" for c in comandi if "'" not in c))
        self.liberi(("python3 -c 'import os; os.system(\"git -C . status\")'",))

    def test_senza_virgolette_ora_sono_fermi(self):
        # G85: le forme che G82 bis teneva libere senza virgolette ora sono ferme, con il motivo che dice come scriverle
        comandi = ("git -C $DIR log -1", "git -C ${DIR} log -1", f"git -C {B}pwd{B} status",
                   "git --git-dir=${G} status", "python3 -c \"import os; os.system('git -C $D status')\"")
        for c in comandi:
            with self.subTest(c):
                self.assertIsNotNone(mp.decidi(c, "ai/x"), c)
        self.assertEqual(mp.decidi("git -C $DIR log -1", "ai/x"), ("blocca", mp.MOTIVO_VIRGOLETTE))

    def test_gh_di_tutti_i_giorni(self):
        comandi = ('gh pr view "$PR"', "gh api repos/o/r/pulls/$N", 'gh api "repos/$R/pulls"', "gh run view $ID",
                   'gh pr list --search "$Q"', 'gh release create "$TAG" dist/*', "gh co $N", 'gh browse "$F"',
                   'gh pr -R "$R" view 5', "gh pr view $(git rev-parse --abbrev-ref HEAD)", "gh pr checks 988")
        self.liberi(comandi)
        # G91: la variabile la apre la shell di dentro (testo fra apici semplici): resta libera
        self.liberi(("python3 -c 'import os; os.system(\"gh pr view $N\")'",))

    def test_gh_riletto_con_la_variabile_di_fuori_ora_e_fermo(self):
        # G91: la shell di fuori apre la variabile prima e il valore viene riletto come comando: ora è fermo,
        # con il motivo che dice come scriverlo; senza variabile resta libero
        self.assertEqual(mp.decidi("python3 -c \"import os; os.system('gh pr view $N')\"", "ai/x"),
                         ("blocca", mp.MOTIVO_RILETTO))
        self.liberi(("python3 -c \"import os; os.system('gh pr view 5')\"",))


@unittest.skipUnless(shutil.which("bash"), "serve bash")
class TestLaShellRicomponeIlSottocomando(unittest.TestCase):
    """G82 bis, con la shell vera e comandi innocui: la shell ricompone davvero la parola."""

    def _bash(self, testo):
        fuori = subprocess.run(["bash", "-c", testo, "bash"], capture_output=True, text=True, timeout=30,
                               env={**os.environ, "LC_ALL": "C", "Z": ""})
        return fuori.stdout + fuori.stderr

    def test_echo_stampa_la_parola_intera(self):
        uscita = self._bash(f"echo pu{B}{B}sh pu$()sh pu$!sh pu$1sh p$(echo us)h pu\"$Z\"sh pu$Z'sh' pus$@h")
        self.assertEqual(uscita.split(), [P] * 8)

    @unittest.skipUnless(shutil.which("git"), "serve git")
    def test_git_esegue_il_sottocomando_ricomposto(self):
        for testo in (f"git ver{B}{B}sion", "git ver$()sion", "git vers$(echo io)n", 'git ver"$Z"sion',
                      "git versi$1on", "git ver$!sion"):
            with self.subTest(testo):
                self.assertIn("git version", self._bash(testo))
                # il guardiano non sa quale comando nasce: anche il comando innocuo scritto così è fermo
                self.assertIsNotNone(mp.decidi(testo, "ai/x"))


if __name__ == "__main__":
    unittest.main()
