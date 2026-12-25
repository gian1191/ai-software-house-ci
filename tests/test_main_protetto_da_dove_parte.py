"""Ordine G57c (sessione L412): il guardiano del lucchetto sa da quale cartella parte un comando e quale comando fanno partire
davvero `sudo`, `env` e simili; e non ferma più qualche comando che il lucchetto non lo tocca.

Ordine G57d (sessione L423): conta anche che cosa può prendere un comando che cancella senza scrivere i nomi.

Le forme si giudicano soltanto. Quelle lanciate davvero (`TestGitVero`) girano in un progetto finto.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

GANCIO = "tools/git-hooks/pre-push"
GANCI = "/x/tools/git-hooks"


def evento(comando, cartella):
    return {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(cartella)}


class Base(unittest.TestCase):
    def fermati(self, comandi, *motivi, da="/x"):
        for c in comandi:
            with self.subTest(c, da=da):
                risultato = mp.da_evento(evento(c, da))
                self.assertTrue(risultato and risultato[0] == "blocca", c)
                if motivi:
                    self.assertIn(risultato[1].removesuffix(mp.NOTA_VALORI).removesuffix(mp.NOTA_DAVANTI), motivi, c)

    def liberi(self, comandi, da="/x"):
        for c in comandi:
            with self.subTest(c, da=da):
                self.assertIsNone(mp.da_evento(evento(c, da)), c)


class TestInDueTempi(Base):
    """La sessione è già in una cartella: il comando da solo non la nomina."""

    def test_nella_cartella_del_lucchetto(self):
        comandi = ("rm pre-push", "echo x > pre-push", "chmod -x ./pre-push", "cp /tmp/x pre-push", "sed -i s/a/b/ pre-push", "mv PRE-PUSH /tmp/x")
        self.fermati(comandi, mp.MOTIVO_GANCI, da=GANCI)
        self.fermati(comandi, mp.MOTIVO_GANCI, da="/x/.git/hooks")
        self.fermati(("rm pre-push",), mp.MOTIVO_GANCI, da="/x/TOOLS/Git-Hooks")
        self.fermati(("git checkout HEAD~1 -- pre-push", "git restore .", "git -C . stash"), mp.MOTIVO_GANCI_VECCHI, da=GANCI)
        self.fermati(("rm *", 'rm "p"*'), mp.MOTIVO_CHIARO, da=GANCI)

    def test_da_una_cartella_vicina(self):
        self.fermati(("cd git-hooks && rm pre-push", "rm git-hooks/pre-push"), mp.MOTIVO_GANCI, da="/x/tools")
        self.fermati(("rm g*/pre-push", "rm -rf g*/"), mp.MOTIVO_CHIARO, da="/x/tools")
        self.fermati(("rm g*/pre-push",), mp.MOTIVO_CHIARO, da="/x/TOOLS")
        self.fermati(('cd "$D"; cd /x/tools; rm g*/pre-push', "cd /x/tools && rm g*/pre-push", 'cd "$D"; cd .; rm pre-push'), mp.MOTIVO_CHIARO)
        self.fermati(('cd "$D"; cd .git; cd hooks; rm pre-push',), mp.MOTIVO_GANCI)
        self.assertEqual([mp._copre_i_ganci(p) for p in ("$D", "*", "[t]ools", "$D/docs")], [False, True, True, False])
        self.liberi(("cd hooks && rm update", 'cd "$D"; cd .git; cd ../docs; rm x'))
        self.fermati(("rm ../pre-push", "cd .. && rm pre-push", "git -C .. restore pre-push"), mp.MOTIVO_GANCI, mp.MOTIVO_GANCI_VECCHI, mp.MOTIVO_CHIARO, da=GANCI + "/a")
        self.fermati(("rm ../../hooks/pre-push", "rm ../../h*/pre-push"), mp.MOTIVO_GANCI, mp.MOTIVO_CHIARO, da="/x/.git/worktrees/w")

    def test_nella_cartella_di_git(self):
        self.fermati(("echo x > config", "rm hooks/pre-push", "cd hooks && rm pre-push"), mp.MOTIVO_TUTTI, mp.MOTIVO_GANCI, da="/x/.git")
        self.fermati(("echo x > config",), mp.MOTIVO_TUTTI, da="/x/.config/git")
        self.fermati(("echo x > config", "zz cd /tmp; echo x > config"), mp.MOTIVO_TUTTI, mp.MOTIVO_CHIARO, da="/x/.GIT")

    def test_codice_in_riga(self):
        self.fermati(("""python3 -c "open('pre-push', 'w')" """, """python3 -c "open('PRE-PUSH', 'w')" """), mp.MOTIVO_GANCI, da=GANCI)
        self.fermati(("""python3 -c "open('config', 'w')" """, """python3 -c "open('hooks/x', 'w')" """, """python3 -c "open('CONFIG', 'w')" """), mp.MOTIVO_TUTTI, da="/x/.git")
        self.fermati(("""python3 -c "open('config', 'w')" """,), mp.MOTIVO_TUTTI, da="/x/.GIT")
        self.liberi(("""python3 -c "open('config', 'w')" """, """python3 -c "print('pre-push')" """))

    def test_restare_e_tornare(self):
        """`cd .`, `cd -` e `popd` non fanno dimenticare dove si era."""
        for giro in ("cd . && ", "cd /tmp && cd - && ", "pushd /tmp; popd; ", "cd /tmp; pushd /var; popd; cd -; "):
            self.fermati((giro + "rm pre-push",), mp.MOTIVO_GANCI, mp.MOTIVO_CHIARO, da=GANCI)
            self.liberi((giro + "rm x.txt",))
        self.fermati(("X=a; pushd /tmp; popd; rm pre-push",), mp.MOTIVO_GANCI, mp.MOTIVO_CHIARO, da=GANCI)
        self.fermati(("zz cd /tmp; rm pre-push",), da=GANCI)
        self.fermati(("A=pre-push; pushd /tmp; popd; rm $A; git status",), da=GANCI)
        stato = {"dove": {"git": False, "ganci": False, "passati": {"ganci"}, "veniva": None}, "posti": [], "ramo": "ai/x"}
        mp._torna_indietro(stato, None)
        self.assertEqual(stato["posti"], [("ai/x", stato["dove"])])  # anche dove si provano più posti insieme
        self.assertEqual(stato["dove"]["ganci"], "forse")
        self.fermati(("zz cd tools/git-hooks; rm pre-push", "zz cd .git; echo x > config", "zz cd .git; zz cd docs; echo x > config"))
        self.liberi(("A=docs/a.md; pushd /tmp; popd; rm $A; git status", "git status; zz cd docs; rm a.txt"))
        self.fermati(("pushd /tmp; popd; rm -rf g*",), mp.MOTIVO_CHIARO, da="/x/tools")

    def test_uscire_libera(self):
        self.liberi(("cd .. && rm x.txt", "cd ../.. && git checkout ai/x", "cd /x && rm docs/a.md", "ls", "cat pre-push", "git status",
                     "git diff pre-push", "echo x > /tmp/a", "rm ../../docs/a.md"), da=GANCI)

    def test_il_lavoro_di_ogni_giorno(self):
        for da in ("/x", "/x/docs", "/x/tools", "/x/tools/hooks", "/x/work/l1"):
            self.liberi(("rm a.txt", "echo x > config.json", "git checkout ai/x", "git restore a.py", "rm *.pyc", "git commit -m x",
                         "git stash", "python3 -c 'print(1)'", "ps aux | ag zsh", "xargs -0 -I% bash -c %", "cd docs && rm a.md", "cd .. ; ls", 'cd "$D" && rm a.md'), da=da)

    def test_la_stessa_cartella_si_chiede_a_git_una_volta_sola(self):
        with mock.patch.object(mp.comune, "git", return_value="ai/x") as git:
            self.liberi(("env -C a git status; cd a; cd -; " * 100,))
        self.assertLess(git.call_count, 5)

    def test_senza_cartella_resta_dalla_parte_sicura(self):
        for senza in ({}, {"cwd": ""}, {"cwd": None}):
            with self.subTest(senza):
                self.assertEqual(mp.da_evento({"tool_input": {"command": "rm pre-push"}, **senza}), ("blocca", mp.MOTIVO_CHIARO))
                self.assertIsNone(mp.da_evento({"tool_input": {"command": "rm a.txt; git status"}, **senza}))


class TestLanciatoDaUnAltro(Base):
    """`sudo`, `env` e simili: la parola dopo un'opzione è il comando, o il valore dell'opzione, e possono cambiare cartella."""

    def test_la_parola_dopo_l_opzione(self):
        self.fermati((f"sudo -n rm {GANCIO}", f"sudo -k rm {GANCIO}", f"sudo -s rm {GANCIO}", f"sudo -n tee {GANCIO}", f"sudo -n sudo -n rm {GANCIO}",
                      f"sudo -n bash -c 'rm {GANCIO}'", f"sudo -nu root rm {GANCIO}", f"sudo --user root rm {GANCIO}", f"sudo -n timeout -k 5 9 rm {GANCIO}",
                      f"nice -n 5 rm {GANCIO}", f"zz sudo -n rm {GANCIO}", f"SUDO -n rm {GANCIO}"), mp.MOTIVO_GANCI)
        self.assertEqual(mp._comando_lanciato(["X=1", "timeout", "-k", "5", "9", "Nice", "-n", "5", "rm", "a"]), (["rm", "a"], None))
        self.fermati((f"sudo -n git checkout HEAD~1 -- {GANCIO}",), mp.MOTIVO_GANCI_VECCHI)
        self.fermati(("sudo -n git push origin sviluppo",))

    def test_la_cartella(self):
        self.fermati(("env -C tools/git-hooks rm pre-push", "env -Ctools/git-hooks rm pre-push", "env --chdir=tools/git-hooks rm pre-push",
                      "env --ch tools/git-hooks rm pre-push", "env -iC tools/git-hooks rm pre-push", "env -u X -C tools env -C git-hooks rm pre-push",
                      "sudo -D tools/git-hooks rm pre-push", "sudo -n --chdir tools/git-hooks rm pre-push", "setsid env -C tools/git-hooks rm pre-push",
                      "env -u X -C tools/git-hooks rm pre-push", "X=1 ENV -C tools/git-hooks rm pre-push", "zz env -C tools/git-hooks rm pre-push nice ls"),
                     mp.MOTIVO_GANCI)
        self.fermati(('env -C "$D" rm pre-push',), mp.MOTIVO_CHIARO)
        self.fermati(("env -C tools git checkout HEAD~1 -- 'g*'",), mp.MOTIVO_CHIARO, mp.MOTIVO_GANCI_VECCHI)
        self.fermati(("env -C . rm pre-push", "env -C .. rm git-hooks/pre-push"), mp.MOTIVO_GANCI, da=GANCI)

    def test_il_testo_di_env(self):
        self.fermati((f"env -S rm {GANCIO}", f"env -Srm {GANCIO}", "env -S '-C tools/git-hooks rm' pre-push", "env --split-string='-C tools/git-hooks' rm pre-push"),
                     mp.MOTIVO_GANCI)

    def test_ferma_il_comando_e_non_quello_dopo(self):
        """La cartella vale solo per il comando lanciato."""
        self.liberi(("env -C tools/git-hooks ls; rm a.txt", "env -C tools/git-hooks cat pre-push; git checkout ai/x"))

    def test_liberi(self):
        self.liberi(("sudo -n apt-get install git", "sudo -E apt-get install -y git", "sudo -u postgres psql", "env -C docs rm a.md", "env -i PATH=/bin git log",
                     "nice -n 5 git status", "echo env -C tools/git-hooks rm pre-push", "grep -rn 'x' docs env -C tools/git-hooks rm pre-push",
                     "timeout -k 5 10 git fetch origin", "env", "sudo -n", "env -S \"rm 'x\" a", "sudo -", "env -C"))

    def test_tante_volte_risponde_subito(self):
        self.fermati(("sudo -n " * 900 + f"rm {GANCIO}",))
        self.fermati(("env -C a " * 500 + "git status",), mp.MOTIVO_CHIARO)  # troppe letture: si ferma, non si perde per strada

    def test_due_lanciatori_nello_stesso_comando(self):
        """Il secondo, innocuo, non cancella il fermo del primo."""
        self.fermati(("timeout 5 sudo -D tools/git-hooks . env -C docs /tmp/x git restore",
                      "env -C tools/git-hooks pre-push timeout 5 rm env -C docs sudo -n echo"))


class TestFalsiAllarmi(Base):
    """Nota 4 del giudizio 1098: comandi che il lucchetto non lo toccano."""

    def test_il_nome_solo_nel_messaggio(self):
        self.liberi(('git stash push -m "prova tools/git-hooks" -- docs', "git stash push --message 'tools/git-hooks' -- docs",
                     "git stash push --message=tools/git-hooks -- docs"))
        self.fermati((f"git stash push -m x -- {GANCIO}", f"git stash push -m -m {GANCIO}", f"git stash push -- -m {GANCIO}",
                      f"git stash push -m x {GANCIO}", f"git stash -m {GANCIO}"), mp.MOTIVO_GANCI_VECCHI)

    def test_un_giro_su_nomi_scritti_per_esteso(self):
        self.liberi(("for f in docs/a.md tools/x.py; do git checkout origin/sviluppo -- $f; done",
                     'for f in docs/a.md; do git restore -s HEAD~1 -- "$f"; done', "for x in a.py; do git checkout HEAD~1 -- ${x} ; done"))
        self.fermati((f"for f in docs/a.md {GANCIO}; do git checkout origin/sviluppo -- $f; done", "for f in docs tools; do git checkout HEAD~1 -- $f; done",
                      "for f in docs/a.md; do git checkout HEAD~1 -- $g; done", "for f in *; do git checkout HEAD~1 -- $f; done",
                      "for f in a.py; do git checkout HEAD~1 -- $f; done; git checkout HEAD~1 -- $f", "for f in a.py\ntools; do git checkout HEAD~1 -- $f; done",
                      "for f in " + "a.py " * 60 + "; do git checkout HEAD~1 -- $f; done"))

    def test_la_frase_dice_di_scrivere_i_nomi(self):
        for comando in ("git diff --name-only HEAD~1 | xargs git checkout HEAD~1 --", "git checkout HEAD~1 -- .", 'git checkout HEAD~1 -- "$f"'):
            with self.subTest(comando):
                self.assertIn("per esteso", mp.da_evento(evento(comando, "/x"))[1])


class TestSenzaNomi(Base):
    """Ordine G57d: conta da dove parte una cancellazione e che cosa può prendere, non solo i nomi scritti."""

    def test_find_dentro_la_cartella_del_lucchetto(self):
        self.fermati(("find . -type f -delete", "find -delete", "find . -name 'p*' -delete", "find . -maxdepth 1 -delete", "find ./ ! -name x -delete",
                      "/usr/bin/find . -delete", "sudo -n find . -delete", "zz find . -delete"), mp.MOTIVO_SENZA_NOMI, da=GANCI)
        self.fermati(("env -C tools/git-hooks find . -name 'pre*' -delete", "cd tools/git-hooks && find . -delete", "find tools/git-hooks -delete",
                      "find docs tools/git-hooks/pre-push -delete", "D=tools/git-hooks; find $D -delete", "find t*/g*/ -delete"), mp.MOTIVO_SENZA_NOMI)
        self.fermati(("find . -delete", "cd hooks && find . -type f -delete"), da="/x/.git")
        self.liberi(("find . -name '*.pyc' -delete", "find . -type d -delete", "find /tmp/x -delete", "find . -name pre-push", "find .. -type d -delete"), da=GANCI)

    def test_find_da_una_cartella_che_lo_contiene(self):
        self.fermati(("find git-hooks -delete", "find . -name pre-push -delete", "find . -iname 'PRE*' -delete", "find . -path '*hooks/*' -delete",
                      "cd .. && find tools -type f -delete", "find ../tools -delete"), mp.MOTIVO_SENZA_NOMI, da="/x/tools")
        self.fermati(('cd "$D" && find . -delete', "zz cd docs; find .. -delete", "find tools -delete"), mp.MOTIVO_SENZA_NOMI)
        self.assertEqual(mp.decidi("find . -delete", "ai/x"), ("blocca", mp.MOTIVO_SENZA_NOMI))  # non si sa da dove parte
        self.liberi(("find hooks -delete", "find . -name '*.pyc' -delete"), da="/x/tools")
        self.fermati(("find . -type f -delete",), da="/x/TOOLS")  # sul Mac è la stessa cartella
        self.fermati(("find $D/tools -delete", "find $D/git-hooks -delete", "find $D/pre-push -delete"))
        self.liberi(('find "$D" -delete', "find $D/docs/a -delete", "find -H docs -delete", "find docs -delete", "cd docs && find . -type f -delete", "cd /tmp/non-esiste && find . -delete"))

    def test_senza_sapere_dove_si_e(self):
        dove = {"git": False, "ganci": False, "qui": None, "sopra": False}
        self.assertEqual(mp._lucchetto_da("tools", dove), [None])  # potrebbe essere la nostra
        self.assertEqual(mp._lucchetto_da("docs", dove), [])

    def test_che_cosa_prende_find(self):
        """L'espressione si legge come fa `find`: `-o`, `!`, le parentesi, la virgola."""
        prende = ("", "-type f", "-type f,l", "-name '*' ", "-name '[!a]*'", "-not -name '*.pyc'", "! -name a ! -name b", "-name a -o -type f", "-name a -or -name 'pre-*'",
                  "\\( -name a -o -name 'p*' \\)", "'(' -name a -o -type f ')'", "! \\( -name a -o -name b \\)", "-name a , -type f", "-type f , -type f", "-size +0", "-name $X", "-name 'a\\*'", "-name '[^a]*'",
                  "-path './*'", "-path './t*/pre-push'", "-regex '.*'", "-maxdepth 3", "-maxdepth x", "-newermt 2020-01-01", "-exec echo {} \\;", "-exec echo + -name a \\;", "-printf %p",
                  "-fprintf /tmp/a %p", "-nuova", "-name a -exec true \\; -o -true", "! ! -type f", "-files0-from /tmp/a", "\\( " * 60 + "-name a" + " \\)" * 60, "-false -o -prune", "-a -type f", "!")
        lascia = ("-name '*.pyc'", "-iname '*.PYC'", "-type d", "-type d -empty", "-empty", "-name a -type f", "-type f -name '*.py[co]'", "\\( -name '*.pyc' -o -name '*.pyo' \\)",
                  "-type f \\( -name '*.a' -o -name '*.b' \\)", "! -type f", "-not \\( -type f -o -name x \\)", "-path './docs/*'", "-path '*/__pycache__/*'", "-maxdepth 1 -type f", "-maxdepth 2",
                  "-false", "-name a -o -name b", "-type f , -name a", "-exec echo {} + -name a", "-path ./docs -prune -o -name '*.log'", "-type f -name",
                  "-name 'a b'", "-name a \\( -name b -o -delete \\)", "! -print", "-fprintf /tmp/a -delete -name a")
        with tempfile.TemporaryDirectory() as cartella:
            gancio = Path(cartella).resolve() / GANCIO
            gancio.parent.mkdir(parents=True)
            gancio.write_text("nuovo")
            radice = gancio.parents[2]
            self.fermati([f"find . {e} -delete" for e in prende], mp.MOTIVO_SENZA_NOMI, da=radice)
            self.liberi([f"find . {e} -delete" for e in lascia], da=radice)
            self.fermati(("find . -name a -delete -o -delete", "find -H -D exec . -delete", "find -O3 -- . -type f -delete", f"find {radice.parent} -name pre-push -delete",
                          "find ./tools/../ -type f -delete", "X='a -o -type f'; find . -name $X -delete"), mp.MOTIVO_SENZA_NOMI, da=radice)
            self.liberi(("find . -delete", "find ../tools/hooks -delete", "find . -name '*.pyc' -type f -print -delete"), da=gancio.parents[2] / "docs")
            self.liberi(("find . -type f -delete",), da="/usr")

    def test_i_nomi_arrivano_dalla_barra(self):
        self.fermati(("ls | xargs rm", "ls | xargs -n1 sudo rm", "ls | grep pre | xargs rm -f", "ls | xargs truncate -s0", "ls | xargs mv -t /tmp"), mp.MOTIVO_SENZA_NOMI, da=GANCI)
        self.fermati(("find . -type f | xargs rm", "find . -name 'p*' -print0 | xargs -0 rm -f", "find . -type f | sort | xargs unlink", "ls */* | xargs rm", "echo g*/* | xargs rm",
                      "find . \\( -name a -o -name 'p*' \\) | xargs rm", "find . -name a -o -name 'p*' -print | xargs rm"), mp.MOTIVO_SENZA_NOMI, da="/x/tools")
        self.fermati(("find . | xargs rm" + " | xargs rm" * 700,), da="/x/docs")  # troppi pezzi: si ferma, non si perde per strada
        self.liberi(("ls | xargs cat", "ls | xargs wc -l"), da=GANCI)
        self.liberi(("find . -name '*.pyc' | xargs rm", "ls *.log | xargs rm", "find . -type f | xargs grep x", "X=1; ls; find . -name '*.a' | xargs rm", "xargs", "find . -type f | xargs -I% bash -c %", "find . -type f; ls | xargs rm", "find . -type f || ls | xargs rm",
                     "find . -name '*.log' -print -o -type d | xargs rm", "echo $X | xargs rm", "git ls-files -d | xargs rm"), da="/x/tools")

    def test_codice_che_cancella_senza_nomi(self):
        codici = ("python3 -c 'import os;[os.remove(f) for f in os.listdir()]'", "python3 -c 'import shutil,os;shutil.rmtree(os.getcwd())'",
                  "python3 <<'E'\nimport pathlib\nfor f in pathlib.Path().iterdir(): f.unlink()\nE", "ruby -e 'Dir.each_child(Dir.pwd){|f| File.delete f}'",
                  "node -e 'fs.readdirSync(process.cwd()).forEach(f => fs.rmSync(f))'")
        self.fermati(codici[:2], mp.MOTIVO_SENZA_NOMI, da=GANCI)
        self.fermati(codici, da=GANCI)
        self.liberi(codici[:2], da="/x")
        self.liberi(("python3 -c 'print(1)'", "python3 -c 'import os;print(os.listdir())'"), da=GANCI)

    def test_un_terminale_finto(self):
        self.fermati((f"script -qc 'rm {GANCIO}' /dev/null", f"script -q -c 'rm {GANCIO}'", f"script --command='rm {GANCIO}' /tmp/a", f"su root -c 'rm {GANCIO}'",
                      f"flock /tmp/a -c 'rm {GANCIO}'", f"script -q /dev/null rm {GANCIO}", "cd tools/git-hooks && script -qc 'rm pre-push' /dev/null"), mp.MOTIVO_GANCI)
        self.fermati((f"expect -c 'spawn rm {GANCIO}; expect eof'", f"expect <<E\nspawn rm {GANCIO}\nE"))
        self.liberi(("script -qc 'ls tools' /dev/null", "script -q /dev/null git status", "su postgres -c 'psql'", "expect -c 'spawn ls'", "flock /tmp/a -c 'git status'", "script"))


class TestCartellaDiAdessoEDiPrima(Base):
    """Ordine G57d: `~+` è la cartella di adesso, `~-` quella di prima, `~1` una di quelle messe da parte con `pushd`."""

    def test_prendere_da_un_commit(self):
        self.fermati(("git checkout HEAD~1 -- ~+/tools", "git restore -s HEAD~1 ~+/tools", "cd docs && git checkout HEAD~1 -- ~-/tools", "git checkout HEAD~1 -- docs ~+/tools",
                      "for f in docs ~+/tools; do git checkout HEAD~1 -- $f; done", "git checkout HEAD~1 -- ~+", "pushd docs; git checkout HEAD~1 -- ~1/tools", "git checkout HEAD~1 -- ~+0/tools",
                      "D=~+; git checkout HEAD~1 -- $D/tools", "D=$PWD/tools; git checkout HEAD~1 -- ~D"))

    def test_tornare_e_cancellare(self):
        self.fermati(("cd tools/git-hooks; cd /tmp; cd ~-; rm pre-push", "cd tools/git-hooks; cd /tmp; rm ~-/pre-push", "pushd tools/git-hooks; pushd /tmp; rm ~1/pre-push",
                      "cd tools/git-hooks; cd /tmp; echo x > ~-/pre-push", "cd tools/git-hooks; cd /tmp; cd ~-; find . -delete", f"rm ~+/{GANCIO}"))
        self.fermati(("rm ~+/pre-push", "cd ~+ && rm pre-push"), da=GANCI)
        self.liberi(("rm ~+/docs/a.md", "cd docs; cd ~- && rm a.md", "git checkout HEAD~1 -- docs/a.md", "D=docs; git checkout HEAD~1 -- ~D", "ls ~+/tools", "git add ~+/tools", "rm ~/a.md", "cp a.md ~-/b.md"))


class TestGitVero(Base):
    """In un progetto finto con git vero: il lucchetto cambia davvero, e il guardiano sa quando non può cambiare."""

    def setUp(self):
        provvisoria = tempfile.TemporaryDirectory()
        self.addCleanup(provvisoria.cleanup)
        self.progetto = Path(provvisoria.name).resolve() / "progetto"
        self.altro = self.progetto.with_name("altro")
        for cartella, nomi in ((self.progetto, (GANCIO, "docs/a.md", "tools/hooks/x.py")), (self.altro, ("docs/a.md", "b.md"))):
            for testo in ("vecchio", "nuovo"):
                for nome in nomi:
                    file = cartella / nome
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text(testo)
                if testo == "vecchio":
                    self.git(cartella, "init", "-q", "-b", "ai/x")
                self.git(cartella, "add", ".")
                self.git(cartella, "commit", "-qm", testo)

    def git(self, cartella, *argomenti):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *argomenti],
                       cwd=cartella, check=True, capture_output=True)

    def lancia(self, comando, da):
        subprocess.run(["sh", "-c", comando], cwd=da, check=True, capture_output=True)

    def lancia_chiuso(self, comando, da):
        """Per le cancellazioni: solo comandi fissi scritti qui, solo nel progetto finto, senza variabili ereditate (`$D`, `$OLDPWD`, `$HOME`)."""
        self.assertTrue(Path(da).is_relative_to(self.progetto) and not re.search(r"(^|[\s=;'\"])[/~](?![-+])|\.\.", comando), comando)
        subprocess.run(["bash", "-c", "set -e; " + comando], cwd=da, check=True, capture_output=True, timeout=60,
                       env={"PATH": os.environ["PATH"], "HOME": str(self.progetto)})

    def test_dove_il_lucchetto_non_c_e(self):
        gancio = self.progetto / GANCIO
        for comando, da in (("cd docs && git checkout HEAD~1 -- .", self.progetto), ("git -C docs checkout HEAD~1 -- .", self.progetto),
                            ("git checkout HEAD~1 -- .", self.progetto / "docs"), ("git restore -s HEAD~1 -- .", self.progetto / "tools" / "hooks"),
                            (f"cd {self.altro} && git checkout HEAD~1 -- .", self.progetto), ("git restore --source=HEAD~1 -- .", self.altro)):
            with self.subTest(comando, da=da.name):
                self.liberi((comando,), da=da)
                self.lancia(comando, da)
                self.assertEqual(gancio.read_text(), "nuovo")

    def test_le_forme_senza_nomi_cambiano_il_lucchetto_e_sono_ferme(self):
        """G57d: lanciate davvero. In bash, perché `~+` e `~-` sono suoi (e di zsh)."""
        gancio = self.progetto / GANCIO
        for comando, da in (("find . -type f -delete", gancio.parent), ("ls | xargs rm", gancio.parent), ("find git-hooks -delete", self.progetto / "tools"),
                            ("find . -name pre-push -delete", self.progetto / "tools"), ("find . -type f \\( -name a -o -name 'pre*' \\) -delete", self.progetto),
                            ("find . -type f | xargs rm", self.progetto / "tools"), ("python3 -c 'import os;[os.remove(f) for f in os.listdir()]'", gancio.parent),
                            ("git checkout HEAD~1 -- ~+/tools", self.progetto), ("git restore -s HEAD~1 ~+/tools", self.progetto),
                            ("cd docs && git checkout HEAD~1 -- ~-/tools", self.progetto), ("cd tools/git-hooks; cd $HOME/docs; cd ~-; rm pre-push", self.progetto)):
            with self.subTest(comando):
                self.git(self.progetto, "reset", "-q", "--hard")
                self.lancia_chiuso(comando, da)
                self.assertFalse(gancio.exists() and gancio.read_text() == "nuovo")
                self.git(self.progetto, "reset", "-q", "--hard")
                self.fermati((comando,), da=da)

    def test_un_cd_che_forse_non_e_partito(self):
        """G57d: `(cd docs)`, `$(cd docs)`, `cd` in una cartella che non c'è: il comando dopo parte ancora da qui."""
        (self.progetto / "qui").symlink_to(".")
        prende = "find . -type f -delete"
        for giro in ("(cd docs); ", "A=$(cd docs; pwd); ", "cd nope; ", "true || cd docs; ", "false && cd docs; ", "cd docs | true; ", "cd docs & wait; ", "true || cd docs && ", "true || cd docs && true && ", "if false; then cd docs; fi; ",
                     "cd nope && ls; ", "cd nope && cd ../docs; ", "[ -d nope ] && cd docs && ls; ", "X=1; (cd docs); ", "X=1; cd nope; ", "cd nope; cd ../docs/..; ", "cd docs; cd ..; ", "cd docs; cd -; ", "cd docs; cd ~-; "):
            self.fermati((giro + prende,), mp.MOTIVO_SENZA_NOMI, da=self.progetto)
        for giro in ("cd docs; ", "cd docs && ", "true && cd docs && ", "(ls); cd docs; ", "A=$(pwd); cd docs; ", "D=docs; cd $D; ", 'D=$(mktemp -d); cd "$D"; ', "cd nope && ",
                     "(cd docs && ls); cd /usr; ", "X=1; cd docs; ", "X=1; (ls); cd docs; "):
            self.liberi((giro + prende,), da=self.progetto)
        self.fermati(("cd nope; " * 12 + prende, "(cd nope1; cd nope2); " * 9 + "find docs -type f -delete", "cd docs; find ~- -name pre-push -delete", "find ~+/tools -delete", "find $PWD -name 'p*' -delete",
                      "find $D -type f -delete", "find $D -name 'pre*' -delete", "pushd docs; find ~1 -delete", "cd nope; find ~- -delete", "cd ..; find $PWD -name pre-push -delete", 'cd "$OLDPWD"; find qui/ -type f -delete',
                      "false; cd tools/hooks; cd nope; cd ..; find . -type f -delete"), mp.MOTIVO_SENZA_NOMI, da=self.progetto)
        self.liberi(("cd docs; find ~+ -type f -delete", "find ~+/docs -delete", "cd docs; cd ../tools/hooks; find ~-/ -type f -delete", "find $D -name '*.pyc' -delete"), da=self.progetto)
        for comando in ("(cd docs); find . -name pre-push -delete", "cd docs; find ~- -name pre-push -delete"):
            with self.subTest(comando):
                self.git(self.progetto, "reset", "-q", "--hard")
                self.lancia_chiuso(comando, self.progetto)
                self.assertFalse((self.progetto / GANCIO).exists())

    def test_il_dubbio_vale_per_ogni_posto(self):
        """G57d: anche quando il guardiano prova più posti insieme."""
        prima = {"git": False, "ganci": False, "qui": str(self.progetto), "sopra": True}
        dopo = {"git": False, "ganci": False, "qui": str(self.progetto / "docs"), "sopra": False}
        stato = {"dove": dopo, "posti": [("ai/x", dopo), ("ai/y", prima)]}
        mp._resta_anche(prima, stato)
        self.assertEqual([(dove["sopra"], dove.get("anche")) for _, dove in stato["posti"]], [(True, (str(self.progetto),)), (True, None)])

    def test_forse_si_e_ancora_nella_cartella_del_lucchetto(self):
        """G57d: usciti dalla cartella del lucchetto, resta il dubbio per chi nomina proprio quel file."""
        gancio = self.progetto / GANCIO
        self.fermati(("(cd /tmp); rm pre-push", "cd nope; rm pre-push", "true || cd /tmp; rm pre-push", "(cd /tmp); ls | xargs rm"), da=gancio.parent)
        self.liberi(("cd /tmp && rm *.log", "cd ../.. && rm docs/a.md", "cd ../../docs && find . -name '*.pyc' -delete"), da=gancio.parent)
        self.lancia_chiuso("(cd $HOME); rm pre-push", gancio.parent)
        self.assertFalse(gancio.exists())

    def test_nel_dubbio_resta_fermo(self):
        prende = "git checkout HEAD~1 -- ."
        self.fermati((prende, f"cd docs; {prende}", f"cd non-esiste && {prende}", f"cd docs && {prende}\n{prende}", f"cd docs && {prende}; cd ..; {prende}",
                      "cd docs && git checkout HEAD~1 -- ../tools", "cd docs && git checkout HEAD~1 -- :/", "git -C docs checkout non-esiste -- ."), da=self.progetto)
        self.fermati((prende, "git restore -s HEAD~1 -- ."), da=self.progetto / "tools")

    def test_si_torna_indietro_da_un_collegamento(self):
        """`cd l/..`: la shell torna dove sta `l`, non dove porta: lì il lucchetto c'è."""
        (self.progetto / "docs" / "dentro").mkdir()
        (self.progetto / "l").symlink_to("docs/dentro")
        comando = "cd l/.. && git checkout HEAD~1 -- ."
        self.fermati((comando, "cd l/.. && git restore -s HEAD~1 -- ."), mp.MOTIVO_GANCI_VECCHI, da=self.progetto)
        self.fermati(("cd .. && git checkout HEAD~1 -- .",), mp.MOTIVO_GANCI_VECCHI, da=self.progetto / "l")
        self.liberi(("cd l && git checkout HEAD~1 -- ../a.md", "git -C l/.. checkout HEAD~1 -- ."), da=self.progetto)
        self.lancia(comando, self.progetto)
        self.assertEqual((self.progetto / GANCIO).read_text(), "vecchio")

    def test_la_sessione_parte_da_un_collegamento(self):
        (self.progetto / "docs" / "g").symlink_to(self.progetto / "tools" / "git-hooks")
        self.fermati(("rm pre-push", "echo x > pre-push"), mp.MOTIVO_GANCI, da=self.progetto / "docs" / "g")

    def test_fermo_per_un_altra_ragione_o_con_la_cartella_di_casa(self):
        """I file presi non c'entrano, ma il comando è fermo lo stesso; `~` lo cambia la shell, git non lo conosce."""
        with mock.patch.object(mp.comune, "git", return_value="docs/a.md"):  # git dice che il lucchetto non c'è
            self.assertTrue(mp._lontano_dal_lucchetto("git checkout HEAD~1 -- docs", "/x", lambda _: None))
            self.assertFalse(mp._lontano_dal_lucchetto("git checkout HEAD~1 -- docs", "/x", lambda _: ("blocca", "altro")))
        with mock.patch.dict("os.environ", HOME=str(self.progetto)):
            self.fermati(("git checkout HEAD~1 -- docs ~/tools",), mp.MOTIVO_GANCI_VECCHI, da=self.progetto)

    def test_un_commit_senza_il_lucchetto(self):
        """`git restore` toglie i file che quel commit non ha: conta anche quello che c'è adesso."""
        self.git(self.altro, "tag", "senza")
        gancio = self.altro / GANCIO
        gancio.parent.mkdir(parents=True)
        gancio.write_text("nuovo")
        self.git(self.altro, "add", ".")
        self.git(self.altro, "commit", "-qm", "con")
        self.fermati(("git restore -s senza -- .", "git checkout senza -- ."), mp.MOTIVO_GANCI_VECCHI, da=self.altro)
        self.lancia("git restore -s senza -- .", self.altro)
        self.assertFalse(gancio.exists())

    def test_in_due_tempi_il_lucchetto_cambia_ed_e_fermato(self):
        gancio, cartella = self.progetto / GANCIO, (self.progetto / GANCIO).parent
        for comando, da, dopo in (("git checkout HEAD~1 -- pre-push", cartella, "vecchio"), ("echo x > pre-push", cartella, "x\n"),
                                  ("git checkout HEAD~1 -- 'g*'", self.progetto / "tools", "vecchio"), ("git checkout HEAD~1 -- tool?", self.progetto, "vecchio")):
            with self.subTest(comando):
                self.git(self.progetto, "reset", "-q", "--hard")
                self.lancia(comando, da)
                self.assertEqual(gancio.read_text(), dopo)
                esito = subprocess.run([sys.executable, mp.__file__], input=json.dumps(evento(comando, da)), capture_output=True, text=True)
                self.assertEqual(esito.returncode, 2, esito.stderr)


if __name__ == "__main__":
    unittest.main()
