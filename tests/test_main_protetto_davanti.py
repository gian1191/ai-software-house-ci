"""Ordine G96a (sessione L327): il guardiano dei rami principali ferma un comando vietato qualunque cosa ci sia davanti.

Prima guardava solo la prima parola del comando (dopo un elenco corto di parole conosciute). Adesso, se più avanti c'è
git o gh, giudica anche il comando che comincia da lì. Non serve conoscere le parole che lanciano un altro programma:
qui se ne usa anche una inventata sul momento. Si chiede solo il giudizio al guardiano: niente si lancia.
"""
import re
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
UNISCE = "gh pr merge 5"
MAI_VISTA = "q" + uuid.uuid4().hex  # una parola che nessun elenco può conoscere

VIETATI = (
    INVIO, f"git {P} origin main", f"git {P} --force origin sviluppo", f"git {P} origin --delete main",
    f"git -C /x {P} origin HEAD:main", f"git {P} --mirror", f"git {P} --no-verify origin ai/x",
    "git config core.hooksPath /dev/null", "git config -e", "git update-ref refs/heads/main HEAD",
    "git branch -D sviluppo", "git remote add --mirror=push o u", f"git rebase --exec '{INVIO}' x",
    UNISCE, "gh -R o/r pr merge 5", "gh api -X PUT repos/o/r/pulls/5/merge", "gh repo delete o/r",
    "gh api -X DELETE repos/o/r/git/refs/heads/main", "gh alias set m 'pr merge'", "gh pr create --head main",
)
# le famiglie della nota: parole della shell, programmi di sistema, attrezzi installati, lanciatori, solo Linux
FAMIGLIE = {
    "parole della shell": ("noglob", "nocorrect", "-", "coproc", "repeat 3"),
    "programmi di sistema": ("caffeinate", "caffeinate -i", "xcrun", "arch -arm64", "sandbox-exec -n no-network",  # solo-mac: ok
                             "open -a", "launchctl asuser 501", "dtruss"),  # solo-mac: ok
    "attrezzi installati": ("stdbuf -o0", "stdbuf -i0 -o0", "gstdbuf -oL", "gtimeout 5", "gnice", "genv", "flock /tmp/l",
                            "setsid -w", "unbuffer", "chronic", "ts", "faketime now", "fakeroot", "rlwrap", "doas",
                            "pkexec", "chroot /", "runuser -u x --", "ssh-agent", "/usr/bin/stdbuf -o0"),
    "lanciatori": ("uv run", "pipx run", "npx", "poetry run", "pipenv run", "bundle exec", "mise exec --",
                   "direnv exec .", "dotenv run", "op run --", "aws-vault exec x --", "rtk", "rtk proxy",
                   "make -f /dev/null SHELL="),
    "solo Linux": ("ionice -c3", "taskset 1", "chrt 0", "strace", "ltrace", "systemd-run", "nsenter", "unshare",
                   "firejail", "numactl", "cpulimit -l 5", "eatmydata", "proxychains", "torsocks", "tsocks",
                   "dbus-run-session"),
    "mai viste": (MAI_VISTA, f"{MAI_VISTA} -n 5 --lib x", f"/opt/{MAI_VISTA} --", f"{MAI_VISTA} 'due parole'",
                  f"{MAI_VISTA} --nome=valore"),
    "due in fila": (f"{MAI_VISTA} noglob", f"noglob {MAI_VISTA} -v", f"env A=1 {MAI_VISTA}", f"{MAI_VISTA} env -u A",
                    f"sudo -u x {MAI_VISTA} nice -n 5", "! noglob", "time noglob nocorrect"),
}


class Base(unittest.TestCase):
    def fermati(self, comandi, motivo=None, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    if motivo:
                        self.assertIn(motivo, risposta[1], c)

    def liberi(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


class TestQualunqueCosaDavanti(Base):
    def test_ogni_famiglia_con_ogni_azione(self):
        for famiglia, davanti in FAMIGLIE.items():
            with self.subTest(famiglia=famiglia):
                self.fermati([f"{d} {v}" for d in davanti for v in VIETATI], rami=("ai/x",))

    def test_dagli_altri_rami(self):
        self.fermati([f"{d[0]} {v}" for d in FAMIGLIE.values() for v in (INVIO, UNISCE)])

    def test_un_commit_diretto_in_main(self):
        self.fermati((f"{MAI_VISTA} git commit -m x", "noglob git commit --amend"), mp.MOTIVO_MAIN, rami=("main",))
        self.liberi((f"{MAI_VISTA} git commit -m x",), rami=("ai/x",))

    def test_il_motivo_dice_che_cosa_ha_trovato(self):
        self.fermati((f"{MAI_VISTA} {INVIO}",), mp.MOTIVO_MAIN)
        self.fermati((f"{MAI_VISTA} {INVIO}",), mp.NOTA_DAVANTI)

    def test_chi_era_gia_fermo_tiene_il_suo_motivo(self):
        self.assertEqual(mp.decidi(INVIO, "ai/x"), ("blocca", mp.MOTIVO_MAIN))
        self.assertEqual(mp.decidi(f"nohup {INVIO}", "ai/x"), ("blocca", mp.MOTIVO_MAIN))


class TestComeEScrittoIlNome(Base):
    def test_percorso_virgolette_maiuscole(self):
        self.fermati([f"{MAI_VISTA} {g} {P} origin HEAD:main" for g in (
            "/usr/bin/git", "'git'", "g''it", "\\git", "GIT", "=git", "$'\\x67it'", "$\"git\"", "'/opt/a b/git'")])
        self.fermati((f"{MAI_VISTA} /opt/homebrew/bin/gh pr merge 5", f"=git {P} origin HEAD:main"))

    def test_nome_che_arriva_da_una_variabile_o_da_un_comando(self):
        self.fermati([f"{d} {P} origin HEAD:main" for d in (
            "G=git; noglob $G", "G=/usr/bin/git; noglob \"$G\"", "noglob $G", "noglob \"${G}\"", "noglob $(which git)",
            "noglob \"$(command -v git)\"", "noglob $(echo git)", "noglob `which git`", "noglob /usr/bin/g?t")])
        self.fermati((f"C='{INVIO}'; noglob $C", f"bash -c \"noglob \\\"\\$G\\\" {P} origin HEAD:main\"",
                      f"flock /tmp/git $G {P} origin HEAD:main"))  # un file che si chiama git non nasconde quello vero

    def test_nome_scritto_a_codici_dentro_un_altro_comando(self):
        self.fermati((f"echo \"$({MAI_VISTA} $'\\x67it' {P} origin HEAD:main)\"",))

    def test_il_valore_scritto_nel_comando_conta(self):
        self.fermati((f"G=git; {MAI_VISTA} $G pus? origin HEAD:main", f"{MAI_VISTA} $(echo git) pus? origin HEAD:main"))
        self.liberi((f"X=ls; {MAI_VISTA} $X {P} origin main", f"{MAI_VISTA} $(echo ls) {P} origin main"), rami=("ai/x",))

    def test_la_variabile_al_primo_posto(self):
        self.fermati(("$G pr merge 5", "\"$G\" -R \"$R\" pr merge 5", "noglob $G -R \"$O/r\" pr merge 5"))

    def test_indirizzo_che_non_si_legge(self):
        self.fermati(("noglob gh api repos/$O/$R/git/refs/heads/x -X DELETE",), mp.MOTIVO_CHIARO)

    def test_nome_o_sottocomando_con_le_graffe(self):
        self.fermati((f"noglob {{git,{P}}} origin HEAD:main", f"noglob g{{i,}}t {P} origin HEAD:main",
                      f"noglob git {{{P},}} origin HEAD:main", f"noglob git {P} origin {{ai/x,main}}",
                      "noglob gh {pr,} merge 5", f"noglob {{git,}} {{,{P}}} origin HEAD:main"))

    def test_sottocomando_che_non_si_legge(self):
        self.fermati(("noglob git pus? origin HEAD:main", "noglob git * origin HEAD:main", "noglob gh pr m? 5"),
                     mp.MOTIVO_GIT_SENZA_NOME)


class TestDoveStaIlComando(Base):
    def test_dopo_un_separatore_a_capo_o_fra_parentesi(self):
        n = f"{MAI_VISTA} {INVIO}"
        self.fermati((f"ls; {n}", f"ls && {n}", f"ls || {n}", f"ls | {n}", f"ls & {n}", f"ls\n{n}", f"({n})",
                      f"{{ {n}; }}", f"x=$({n})", f"echo \"$({n})\"", f"echo `{n}`", f"if true; then {n}; fi",
                      f"for i in 1 2; do {n}; done", f"f() {{ {n}; }}; f", f"cat <<'E'\ntesto\nE\n{n}",
                      f"{n} > /dev/null 2>&1", f"2>&1 {n}", f"ls \\\n && {n}", f"{MAI_VISTA} \\\n {INVIO}",
                      f"coproc N {{ {INVIO}; }}", f"find . -exec {n} \\;",
                      f"find . -exec {MAI_VISTA} git branch x \\;"))

    def test_dentro_un_testo_riletto(self):
        n = f"{MAI_VISTA} {INVIO}"
        self.fermati((f"bash -c '{n}'", f"zsh -c '{n}'", f"eval '{n}'", f"eval {n}", f"bash <<< '{n}'",
                      f"echo '{n}' | bash", f"bash <<'EOF'\n{n}\nEOF", f"sh -c 'bash -c \"{n}\"'"))

    def test_una_shell_o_eval_dopo_una_parola_mai_vista(self):
        for dentro in (f"GIT {P} origin HEAD:main", "gh api graphql -f query=\"mutation{mergePullRequest(a:1){x}}\"",
                       f"$G {P} origin HEAD:main"):
            self.fermati((f"{MAI_VISTA} bash -c '{dentro}'", f"noglob eval '{dentro}'"))

    def test_env_che_spezza_un_testo(self):
        self.fermati((f"{MAI_VISTA} env -S '{INVIO}'", f"noglob /usr/bin/env -i --split-string '{INVIO}'",
                      f"{MAI_VISTA} env --split-string='{INVIO}'"))
        self.liberi((f"{MAI_VISTA} env -S 'git status'", f"{MAI_VISTA} env -S", f"sort -S '{INVIO}'"))


class TestUnAltroCheLancia(Base):
    """Giudizio della PR 1032: `xargs` come seconda parola, e i suoi parenti (`find`, una shell che legge dalla barra)."""

    def test_xargs_dopo_un_altra_parola(self):
        self.fermati([f"{prima} | {d} {x}" for d in ("noglob", "setsid", "caffeinate -i", MAI_VISTA) for prima, x in (  # solo-mac: ok
            ("echo HEAD:main", f"xargs git {P} origin"), ("echo HEAD:main", f"xargs -n1 git {P} origin"),
            ("echo HEAD:main", f"xargs -I% git {P} origin %"), ("echo HEAD:main", f"env A=1 xargs git {P} origin"),
            ("echo HEAD:main", f"/usr/bin/xargs git {P} origin"), ("echo 5/merge", "xargs gh api -X PUT"),
            ("git branch | grep x", "xargs git branch -D"), ("echo x", f"xargs {MAI_VISTA} git branch -D"),
            ("echo pr", f"xargs -I% {MAI_VISTA} gh % merge 5"))])

    def test_find_dopo_un_altra_parola(self):
        self.fermati((f"{MAI_VISTA} find . -exec git branch -D {{}} \\;",
                      f"{MAI_VISTA} find . -exec grep x {{}} \\; -exec bash -c '$G {P} origin main' \\;"))

    def test_una_shell_che_legge_dalla_barra(self):
        self.fermati((f"echo 'GIT {P} origin main' | {MAI_VISTA} bash", f"cat x.sh | {MAI_VISTA} bash",
                      f"{MAI_VISTA} bash <<< 'GIT {P} origin main'"))

    def test_troppi_uno_dentro_l_altro(self):
        self.fermati((f"{MAI_VISTA} " + "xargs " * 12 + "ls",), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.liberi((f"{MAI_VISTA} xargs xargs ls",), rami=("ai/x",))

    def test_i_filtri_restano_liberi(self):
        self.liberi(("echo a | nohup sh -c sh", "ls | grep bash", "ls | sort bash", "find . -name '*.py' -exec grep -l git {} +",
                     "nohup find . -name '*.py' -exec /usr/bin/grep -l git {} +", "docker ps | nohup xargs docker rm",
                     f"{MAI_VISTA} /usr/bin/find . -exec wc -l git {{}} +"))

    def test_un_fermo_ha_una_nota_sola(self):
        risposta = mp.decidi(f"{MAI_VISTA} find . -exec {MAI_VISTA} git branch -D main \\;", "ai/x")
        self.assertEqual(risposta[1].count(mp.NOTA_DAVANTI), 1)


class TestValoriScrittiNelComando(Base):
    """Giudizio della PR 1032: programma e sottocomando in due variabili, con i valori scritti nel comando."""

    def test_programma_e_sottocomando_in_due_variabili(self):
        self.fermati([f"G=git; S={P}; {d} {c} origin HEAD:main" for d in ("setsid", "noglob", MAI_VISTA)
                      for c in ("$G $S", "\"$G\" \"$S\"", "${G} ${S}", "git $S", "$X $S")])
        self.fermati((f"S=merge; {MAI_VISTA} $(which gh) pr $S 5", f"{MAI_VISTA} $(echo git) $(echo {P}) origin main"))

    def test_valori_di_riserva(self):
        self.fermati((f"setsid ${{G:-git}} ${{S:-{P}}} origin HEAD:main", f"setsid ${{G-git}} ${{S:={P}}} origin main",
                      f"setsid ${{G-git}} ${{S-{P}}} origin main"))
        # quello vero può essere un altro: scritto prima, o arrivato da fuori
        self.fermati((f"S={P}; {MAI_VISTA} git ${{S:-status}} origin main", f"{MAI_VISTA} git ${{S:-status}} origin main"))
        self.liberi(("setsid ${G:-ls} ${S:-main}", "setsid ${G:-git} status"))

    def test_valori_innocui_o_sconosciuti_restano_liberi(self):
        self.liberi(("A=x; B=y; sort \"$A\" \"$B\"", "sort \"$A\" \"$B\"", f"S={P}; sort \"$A/x.py\" $S main",
                     f"G=git; S=status; {MAI_VISTA} $G $S"))

    def test_gh_non_si_nasconde_dietro_una_cartella(self):
        self.fermati((f"{MAI_VISTA} -u git -C gh pr merge 5",))


class TestCommenti(Base):
    def test_un_apostrofo_in_un_commento_non_nasconde_il_comando(self):
        self.fermati((f"# l'ho\nnoglob {INVIO}\n# l'ho", f"noglob {UNISCE} # l'ho", f"ls # l'ho\nnoglob {UNISCE}",
                      f"echo \"$(\n# l'ho\nnoglob {INVIO}\n# l'ho\n)\"", f"echo `# l'ho\nnoglob {INVIO}\n# l'ho\n`",
                      f"(# l'ho\nnoglob {INVIO}\n# l'ho\n)"))

    def test_un_cancelletto_che_non_e_un_commento_non_nasconde_il_resto(self):
        self.fermati((f"echo ${{x/ #/}}; noglob {INVIO}", f"ls (#i)x; noglob {INVIO}", f"ls a#b; noglob {INVIO}",
                      f"echo \\# ; noglob {INVIO}", f"echo '# a' \"# \\\"b\"; noglob {INVIO}",
                      f"echo ${{x}} }} # a\nnoglob {INVIO}"))

    def test_un_testo_in_un_commento_resta_libero(self):
        self.liberi((f"ls # non fare {INVIO}", f"# non fare {INVIO}\nls", f"git status;# poi {UNISCE}", f"{{ ls; }} # poi {UNISCE}",
                     "echo a > config; (# prima\ncd .git)"))

    def test_che_cosa_resta(self):
        for testo, tutti, certi in (("a # b\nc", "a \nc", "a \nc"), ("a#b", "a#b", "a#b"), ("\\ #b", "\\ #b", "\\ #b"),
                                    ("a 'b # c", "a 'b ", "a 'b "),
                                    ("${x/ #/}", "${x/ ", "${x/ #/}"), ("(#i)", "(", "(#i)"), ("${x} # a", "${x} ", "${x} ")):
            with self.subTest(testo=testo):
                self.assertEqual((mp._senza_commenti(testo, False), mp._senza_commenti(testo, True)), (tutti, certi))


class TestRestaLibero(Base):
    def test_lavori_normali_dietro_un_altra_parola(self):
        self.liberi([f"{d} {c}" for d in ("caffeinate -i", "stdbuf -oL", "noglob", MAI_VISTA) for c in (  # solo-mac: ok
            "git status", "git fetch -q origin", "git log --oneline -3", f"git {P} -u origin ai/x", "gh pr view 5",
            "gh pr list --json title", "gh api repos/o/r/pulls/5", "git -C /tmp/git log", "git config --get user.name")])

    def test_git_e_gh_nominati_da_un_altro_comando(self):
        self.liberi(("which git gh", "brew install git gh jq", "brew install {git,gh}", "type git", "echo git status",
                     "grep -rn git tests/", "grep -rn git *", "grep -n git *.md", "ls git *.md", "wc -l gh *.py",
                     "ls ~/git", "cd ~/git && git status", "cp -r ~/git /tmp/x", "git add tools/git",
                     "git checkout -b ai/git", "find . -name git -type d", "for c in git gh; do type $c; done",
                     f"git {P} origin ai/gh", "ls -d .git/../git"))

    def test_un_testo_fra_virgolette_e_solo_un_testo(self):
        self.liberi((f"echo 'usa {INVIO}'", f"git commit -m 'niente {INVIO}'", f"grep -rn '{INVIO}' docs/",
                     f"gh pr create --draft --body \"niente {INVIO}\""), rami=("ai/x",))

    def test_variabili_che_non_sono_un_programma(self):
        self.liberi(("sort -u \"$A\" main", "python3 \"$S/x.py\" config a b", "[[ \"$A\" == \"$B\" ]]", "sort \"$A\" \"$B\"",
                     "sed -n 1p \"$A\" -x", "for f in \"$A\" \"$B\"; do ls \"$f\"; done", "if test x -o [ push origin main",
                     "launchctl bootstrap \"gui/$(id -u)\" \"$D\"", "find . -exec cp {} push origin main \\;",  # solo-mac: ok
                     "gh run view \"$ID\" --log", "gh api \"repos/$R/pulls\" --paginate"))

    def test_la_cartella_di_git_non_e_un_programma(self):
        # in main: il commit è nella cartella di -C, che sta su un ramo di lavoro
        for c in ("git -C /tmp/git commit -m x", "noglob git -C /tmp/git commit -m x"):
            with self.subTest(comando=c):
                self.assertIsNone(mp.decidi(c, "main", lambda cartella: "ai/x"))
        # G101: una cartella che non si legge può essere quella di main
        self.assertEqual(mp.decidi("git -C \"$D\" commit -m x", "main", lambda cartella: "ai/x"), ("blocca", mp.MOTIVO_CARTELLA))

    def test_una_lettura_in_piu_non_cambia_il_resto(self):
        self.assertIsNone(mp.decidi("noglob git bisect run cd .git; echo a > config", "ai/x"))


class TestTempi(Base):
    def test_troppi_nomi_fermo_in_fretta(self):
        self.fermati(("echo " + "git " * 1000,), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.liberi(("echo " + "git " * 100, "echo " + "$X " * 300), rami=("ai/x",))
        self.fermati(("zz " + "find -exec ls + " * 200,), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.liberi(("zz " + "find -exec ls + " * 50,), rami=("ai/x",))
        # oltre il tetto delle parole da rileggere il tempo smette di crescere in fretta: si confronta lì
        for misure, testo in (((2000, 10_000), lambda n: "echo " + "git " * n), ((500, 2000), lambda n: "zz " + "find -exec ls + " * n),
                              ((1000,), lambda n: "echo " + "$X " * n)):
            with self.subTest(misure=misure):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, misure,
                                   mp._blocchi_della_shell.cache_clear)


class TestFalsiAllarmiConosciuti(Base):
    """Scritti qui perché si sappiano: un testo stampato o cercato senza virgolette. Fra virgolette passano."""

    def test_senza_virgolette_si_ferma(self):
        self.fermati((f"echo {INVIO}", f"grep -rn {UNISCE} docs/"), mp.NOTA_DAVANTI)
        self.assertTrue(re.search("virgolette", mp.NOTA_DAVANTI))


if __name__ == "__main__":
    unittest.main()
