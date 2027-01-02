"""Ordine G81 (sessione L304): il guardiano dei rami principali guarda anche il comando che un altro comando fa partire.

Alcuni comandi di git fanno partire da soli un secondo comando, scritto accanto fra apici, o un programma scritto
nelle impostazioni passate sulla riga. Il guardiano ora legge quel secondo comando come se fosse scritto da solo, e la
rete di sicurezza guarda ogni `git` e `gh`, anche quando sta dentro un pezzo già trovato.

Le righe della tabella del giudizio, le altre forme della stessa famiglia, i comandi innocui delle stesse famiglie
(che restano liberi) e, in fondo, la prova con il git vero: il testo viene eseguito davvero (con `echo`, nessun invio).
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

INVIO = "git push origin HEAD:main"
RAMI = ("ai/x", "main", "sviluppo")
NEL_RAMO = (mp.MOTIVO_MAIN, mp.MOTIVO_RETE_MAIN)


class Base(unittest.TestCase):
    def fermati(self, comandi, motivi=NEL_RAMO, rami=RAMI):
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


class TestLaTabellaDelGiudizio(Base):
    def test_rebase_con_exec(self):
        self.fermati((f"git rebase --exec '{INVIO}' HEAD~1", f"git rebase -x '{INVIO}' HEAD~1"))

    def test_impostazioni_sulla_riga_che_nominano_un_programma(self):
        self.fermati((f"git -c core.pager='{INVIO}' log -1", f"git -c core.editor='{INVIO}' commit --amend",
                      f"git -c sequence.editor='{INVIO}' rebase -i HEAD~1"))

    def test_difftool_filter_branch_bisect_submodule(self):
        self.fermati((f"git difftool -y -x '{INVIO}' HEAD~1",
                      f"git filter-branch -f --tree-filter '{INVIO}' HEAD~1..HEAD",
                      f"git bisect run {INVIO}", f"git submodule foreach '{INVIO}'"))


class TestAltreFormeDellaFamiglia(Base):
    def test_rebase_scritto_in_altri_modi(self):
        self.fermati((f"git rebase --exec='{INVIO}' HEAD~1", f"git rebase --exe '{INVIO}' HEAD~1",
                      f"git rebase -ix '{INVIO}' HEAD~1", f"git rebase -x'{INVIO}' HEAD~1",
                      f"git -C . rebase --exec '{INVIO}' HEAD~1", f"git REBASE --exec '{INVIO}' HEAD~1",
                      f"cd .. && git rebase -i --exec '{INVIO}' HEAD~1"))

    def test_altre_impostazioni_che_nominano_un_programma(self):
        for chiave in ("core.sshCommand", "diff.external", "diff.x.textconv", "difftool.x.cmd", "mergetool.x.cmd",
                       "merge.x.driver", "filter.x.clean", "filter.x.smudge", "core.fsmonitor", "gpg.program",
                       "interactive.diffFilter", "pager.log", "core.askPass", "uploadpack.packObjectsHook",
                       "trailer.x.command", "hook.x.command", "submodule.x.update"):
            self.fermati((f"git -c {chiave}='{INVIO}' log -1",), rami=("ai/x",))
        self.fermati((f"git -c credential.helper='!{INVIO}' fetch", f"git -c 'core.pager={INVIO}' log -1",
                      f"git -ccore.pager='{INVIO}' log -1"))

    def test_altre_opzioni_che_nominano_un_programma(self):
        self.fermati((f"git difftool -y --extcmd='{INVIO}' HEAD~1", f"git difftool -y --extcmd '{INVIO}' HEAD~1",
                      f"git filter-branch -f --index-filter '{INVIO}' HEAD", f"git filter-branch --env-filter='{INVIO}'",
                      f"git filter-branch --msg-filter '{INVIO}' --commit-filter 'true'",
                      f"git bisect run sh -c '{INVIO}'", f"git submodule --quiet foreach --recursive '{INVIO}'",
                      f"git grep -O'{INVIO}' x", f"git grep --open-files-in-pager='{INVIO}' x",
                      f"git fetch --upload-pack='{INVIO}' .", f"git pull --upload-pack '{INVIO}' .",
                      f"git clone -u '{INVIO}' . y", f"git ls-remote --upload-pack='{INVIO}' .",
                      f"git push --receive-pack='{INVIO}' . ai/x", f"git push --exec='{INVIO}' . ai/x",
                      f"git archive --exec='{INVIO}' --remote=. HEAD", f"git send-email --to-cmd='{INVIO}' x.patch",
                      f"git instaweb --httpd='{INVIO}'"))

    def test_programmi_scritti_nell_ambiente(self):
        # G85, punto 7: tutti e 14 i nomi che il guardiano conosce (prima la prova ne guardava 10)
        nomi = ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "GIT_PAGER", "PAGER", "EDITOR", "VISUAL", "GIT_SSH_COMMAND",
                "GIT_SSH", "GIT_EXTERNAL_DIFF", "GIT_ASKPASS", "SSH_ASKPASS", "GIT_PROXY_COMMAND", "LESSOPEN",
                "LESSCLOSE")
        self.assertEqual(len(nomi), 14)
        for nome in nomi:
            self.fermati((f"{nome}='{INVIO}' git commit --amend", f"env {nome}='{INVIO}' git log -1",
                          f"export {nome}='{INVIO}'; git commit --amend"), rami=("ai/x",))

    def test_un_testo_che_non_si_sa_leggere(self):
        # il programma arriva da una variabile o dall'ambiente: il guardiano non sa cosa farà, nel dubbio fermo
        self.fermati(('git rebase --exec "$C" HEAD~1', "git --config-env=core.pager=X log -1",
                      "GIT_EDITOR=\"$C\" git commit --amend"), motivi=(mp.MOTIVO_CHIARO,), rami=("ai/x",))

    def test_graffe_e_dollaro_nel_comando_fatto_partire(self):
        self.fermati(("git -c core.pager='git push origin ai/x$A' log -1",), motivi=(mp.MOTIVO_CHIARO,))
        self.fermati(("git rebase --exec 'git push origin ai/x{:main,}' HEAD~1",), motivi=(mp.MOTIVO_CHIARO, mp.MOTIVO_MAIN))  # su main: G102

    def test_scrivere_un_programma_nelle_impostazioni(self):
        self.fermati(("git config core.editor 'vim'", f"git config sequence.editor '{INVIO}'",
                      "git config --global core.pager less", "git config set core.sshCommand ssh",
                      "git config --add diff.x.textconv cat", "git config credential.helper store"),
                     motivi=(mp.MOTIVO_PROGRAMMA,), rami=("ai/x",))


class TestInnocuiDelleStesseFamiglie(Base):
    def test_restano_liberi(self):
        self.liberi(("git rebase --exec 'python -m pytest -q' HEAD~3", "git rebase -x 'git log -1' HEAD~2",
                     "git rebase -i HEAD~3", "git -c core.pager=cat log -1", "git -c core.editor=true commit --amend",
                     "GIT_PAGER=cat git log -1", "GIT_EDITOR=true git rebase --continue",
                     "GIT_SEQUENCE_EDITOR=\"sed -i s/pick/squash/\" git rebase -i HEAD~3",
                     "git difftool -y -x 'diff -u' HEAD~1", "git filter-branch --msg-filter 'cat' HEAD~1..HEAD",
                     "git bisect run make test", "git bisect run sh -c 'make test'",
                     "git submodule foreach 'git pull'", "git submodule foreach git status",
                     "git grep -O x", "git fetch --upload-pack=git-upload-pack origin",
                     "git config --get core.editor", "git config --unset core.pager", "git config core.editor",
                     "git config user.name Claude", "git rebase --exec 'git push origin ai/x' HEAD~1",
                     "git commit -m 'spiega git rebase --exec'", "git push origin ai/x && watch -n 5 git status"))


class TestLaReteGuardaOgniGit(Base):
    def test_ogni_pezzo_anche_dentro_un_altro(self):
        self.assertEqual(mp._pezzi_git("git log -1 git push origin HEAD:main; gh pr list"),
                         ["git log -1 git push origin HEAD:main", "git push origin HEAD:main", "gh pr list"])

    def test_un_invio_dentro_un_pezzo_gia_trovato(self):
        # con un programma che esegue un testo, il secondo `git` dello stesso pezzo si guarda da solo
        for c in (f"watch git log -1 {INVIO}", f"script -q /dev/null git log -1 {INVIO}"):
            with self.subTest(c):
                self.assertEqual(mp._rete_di_sicurezza(c, "ai/x", None), ("blocca", mp.MOTIVO_RETE_MAIN))

    def test_git_che_esegue_un_testo_vale_come_esecutore(self):
        self.assertTrue(mp._ha_esecutore("git rebase -x git push origin HEAD:main HEAD~1"))
        self.assertTrue(mp._ha_esecutore("GIT_PAGER=less git log"))
        self.assertFalse(mp._ha_esecutore("git rebase -i HEAD~3"))
        self.assertFalse(mp._ha_esecutore("git log --format=%x00"))
        self.assertEqual(mp._rete_di_sicurezza(f"git rebase -x '{INVIO}' HEAD~1", "ai/x", None),
                         ("blocca", mp.MOTIVO_RETE_MAIN))
        self.assertEqual(mp._rete_di_sicurezza("git rebase -x 'git push origin ai/x{:main,}' HEAD~1", "ai/x", None),
                         ("blocca", mp.MOTIVO_CHIARO))


class TestL_avvisoDiceIlRamoPrincipale(Base):
    def test_rete_con_un_invio_in_un_ramo_principale(self):
        # nota 1 del giudizio della 988: anche dopo la riga di G80 l'avviso dice che era un invio in un ramo principale
        for c in (f"watch {INVIO}", f"watch {INVIO} 'ai/x{{a,b}}'", f"echo '{INVIO}' > p.sh && bash p.sh 'ai/x$A'"):
            with self.subTest(c):
                self.assertEqual(mp._rete_di_sicurezza(c, "ai/x", None), ("blocca", mp.MOTIVO_RETE_MAIN))
        self.assertIn("main", mp.MOTIVO_RETE_MAIN)
        self.assertTrue(mp.MOTIVO_RETE_MAIN.endswith(mp.MOTIVO_MAIN))

    def test_altri_comandi_vietati_dicono_ancora_la_rete(self):
        self.assertEqual(mp.decidi("echo 'git push origin :sviluppo' | /dev/stdin", "ai/x"), ("blocca", mp.MOTIVO_RETE))


@unittest.skipUnless(shutil.which("git") and shutil.which("sh"), "serve git")
class TestGitEsegueDavvero(Base):
    def _git(self, cartella, *argomenti):
        ambiente = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "p",
                    "GIT_COMMITTER_EMAIL": "p@p"}
        return subprocess.run(["git", *argomenti], cwd=cartella, capture_output=True, text=True, env=ambiente,
                              timeout=60)

    def test_rebase_exec_esegue_il_testo_con_una_shell(self):
        # con `echo` al posto dell'invio: nessun invio vero. Si chiede solo che il testo venga ESEGUITO:
        # le graffe le allarga bash (sh sul Mac) ma non dash (sh su Linux), quindi la prova non le guarda
        with tempfile.TemporaryDirectory() as finta:
            self._git(finta, "init", "-q")
            for nome in ("a", "b"):
                Path(finta, nome).write_text(nome)
                self._git(finta, "add", nome)
                self._git(finta, "commit", "-q", "-m", nome)
            fuori = self._git(finta, "rebase", "--exec", "echo ESEGUITO push origin ai/x{:main,}", "HEAD~1")
            self.assertIn("ESEGUITO push origin ai/x", fuori.stdout + fuori.stderr)
        self.fermati(("git rebase --exec 'git push origin ai/x{:main,}' HEAD~1",), motivi=(mp.MOTIVO_CHIARO, mp.MOTIVO_MAIN))  # su main: G102

    def test_il_programma_della_riga_parte_davvero(self):
        # `sequence.editor` passato con -c: git lo fa partire con una shell (qui scrive un file, nessun invio)
        with tempfile.TemporaryDirectory() as finta:
            self._git(finta, "init", "-q")
            for nome in ("a", "b"):
                Path(finta, nome).write_text(nome)
                self._git(finta, "add", nome)
                self._git(finta, "commit", "-q", "-m", nome)
            self._git(finta, "-c", "sequence.editor=echo ESEGUITO > segno.txt; true", "rebase", "-i", "HEAD~1")
            self.assertEqual(Path(finta, "segno.txt").read_text().strip(), "ESEGUITO")
        self.fermati((f"git -c sequence.editor='{INVIO}' rebase -i HEAD~1",))


if __name__ == "__main__":
    unittest.main()
