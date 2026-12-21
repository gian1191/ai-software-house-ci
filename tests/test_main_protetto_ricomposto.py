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
                          f"git rebase --exec '{forma}' HEAD~1"), (*SOTTO, *NOME, mp.MOTIVO_RETE))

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


if __name__ == "__main__":
    unittest.main()
