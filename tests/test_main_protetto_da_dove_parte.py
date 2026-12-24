"""Ordine G57c (sessione L412): il guardiano del lucchetto sa da quale cartella parte un comando e quale comando fanno partire
davvero `sudo`, `env` e simili; e non ferma più qualche comando che il lucchetto non lo tocca.

Le forme si giudicano soltanto. Quelle lanciate davvero (`TestGitVero`) girano in un progetto finto.
"""
import json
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
        mp._torna_indietro(stato)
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

    def test_dove_il_lucchetto_non_c_e(self):
        gancio = self.progetto / GANCIO
        for comando, da in (("cd docs && git checkout HEAD~1 -- .", self.progetto), ("git -C docs checkout HEAD~1 -- .", self.progetto),
                            ("git checkout HEAD~1 -- .", self.progetto / "docs"), ("git restore -s HEAD~1 -- .", self.progetto / "tools" / "hooks"),
                            (f"cd {self.altro} && git checkout HEAD~1 -- .", self.progetto), ("git restore --source=HEAD~1 -- .", self.altro)):
            with self.subTest(comando, da=da.name):
                self.liberi((comando,), da=da)
                self.lancia(comando, da)
                self.assertEqual(gancio.read_text(), "nuovo")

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
