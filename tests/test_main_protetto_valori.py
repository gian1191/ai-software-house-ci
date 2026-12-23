"""Ordine G80c (sessione L341): il guardiano dei rami principali prova TUTTI i valori scritti per una variabile.

Prima teneva l'ultimo valore scritto. La shell a volte non lo tiene (dopo una condizione, in una sottoshell, davanti a
un solo comando, dentro una funzione): il guardiano leggeva un comando e ne partiva un altro. Qui si chiede solo il
giudizio al guardiano: niente si lancia.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
UNISCE = "gh pr merge 5"
# posti dove la shell può non tenere il valore: `@` è la scrittura
NON_TENUTI = {
    "condizione": ("[ a = b ] && @", "false && @", "true || @", "if false; then @; fi", "while false; do @; done",
                   "case a in b) @;; esac", "((0)) && @", "[[ a == b ]] && { @; }", "for i in; do @; done"),
    "sottoshell": ("(@)", "( true; @ )", "x=$(@)", "bash -c '@'", "@ & wait", "f() ( @ ); f", "cat <(@)"),
    "catena con la barra": ("echo x | @", "@ | cat", "{ @; } | cat"),
    "un comando solo": ("@ true", "env @ true", "@ sh -c true"),
    "funzione": ("f() { local @; }; f", "f() { @; }", "function g { local @; }; g", "f() { declare -x @; }; f"),
}
FORME = [forma for forme in NON_TENUTI.values() for forma in forme]


class Base(unittest.TestCase):
    def fermati(self, comandi, ramo="ai/x", ramo_di=None):
        for c in comandi:
            with self.subTest(comando=c):
                risposta = mp.decidi(c, ramo, ramo_di)
                self.assertIsNotNone(risposta, c)
                self.assertEqual(risposta[0], "blocca", c)

    def liberi(self, comandi, rami=("ai/x", "main"), ramo_di=None):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo, ramo_di), c)


class TestValoreCheLaShellNonTiene(Base):
    def test_ogni_posto_con_ogni_comando(self):
        for famiglia, forme in NON_TENUTI.items():
            with self.subTest(famiglia=famiglia):
                self.fermati(f"G=git; {forma.replace('@', 'G=ls')}\n$G {P} origin HEAD:main" for forma in forme)
                self.fermati(f"G=gh; {forma.replace('@', 'G=ls')}\n$G pr merge 5" for forma in forme)

    def test_anche_il_valore_buono_puo_essere_quello_finto(self):
        self.liberi(f"G=ls; {forma.replace('@', 'G=echo')}\n$G status" for forma in FORME)

    def test_due_valori_uno_dopo_l_altro(self):
        self.fermati((f"G=ls; f() {{ $G {P} origin main; }}; G=git; f; G=ls", "G=ls; export Z G=gh; G=ls; $G pr merge 5",
                      f"G=git; G=ls $G {P} origin main", f"G=ls G=git; (G=ls); $G {P} origin main"))

    def test_come_si_usa_la_variabile(self):
        usi = ('"$G" @', "${G} @", "setsid $G @", "env $G @", 'eval "$G @"', 'bash -c "$G @"', 'echo "$G @" | bash',
               'bash <<< "$G @"', "bash <<E\n$G @\nE", "B='$G @'; eval \"$B\"", "H=$G; $H @", "echo $($G @)")
        self.fermati(f"G=git; false && G=ls; {uso.replace('@', f'{P} origin main')}" for uso in usi)
        self.fermati((f"G=git; (G=ls); xargs $G {P} origin <<< HEAD:main", "M=merge; (M=view); gh pr $M 5",
                      f"G=git; S={P}; (G=ls; S=log); setsid $G $S origin main"))

    def test_il_comando_intero_in_un_valore(self):
        self.fermati(f"C='{c}'; false && C=ls; {uso}" for c in (INVIO, UNISCE)
                     for uso in ("$C", 'eval "$C"', 'sh -c "$C"', "setsid $C"))

    def test_il_motivo_dice_che_cosa_fare(self):
        motivo = mp.decidi(f"G=git; (G=ls); $G {P} origin main", "ai/x")[1]
        self.assertTrue(motivo.startswith(mp.MOTIVO_MAIN))
        self.assertTrue(motivo.endswith(mp.NOTA_VALORI))
        # chi era già fermo tiene il suo motivo
        self.assertNotIn(mp.NOTA_VALORI, mp.decidi(f"G=ls; G=git; $G {P} origin main", "ai/x")[1])


class TestAltreStradePerScrivereUnValore(Base):
    def test_un_valore_scritto_in_un_altro_modo(self):
        for scrive in ("read G <<< git", "read -r W G <<< 'a git'", "G=(git)", "printf -v G git", ": ${G:=git}",
                       "for G in ls git; do :; done", "for G in $(echo git); do :; done", "G=gi; G+=t", "G=gi; G=${G}t",
                       "G[0]=git", "N=G; export $N=git", "N=G; printf -v $N git", "X=G=git; export $X",
                       "eval 'G=git'", "C='export G=git'; $C", "D='G=git'; eval \"$D\"", "G=$(echo git)", "G=`echo git`",
                       "function s { G=git; }; s", "select G in git; do break; done", "set -- git; for G; do :; done",
                       "for G do :; done", "for G (git ls) :", "foreach G (git ls); :; end", "for H G in a git; do :; done",
                       "command printf -v G git", "set -A G git", "declare -n R=G; R=git", "repeat 1 G=git", "let G=git",
                       "sh -c 'G=git'; read -r H G"):
            self.fermati((f"{scrive}; false && G=ls; $G {P} origin main",))

    def test_un_elenco_con_il_suo_nome(self):
        self.fermati(("(G=ls); G+=(git); $G branch -D main",))
        self.fermati(("declare G=(git); $G commit -m x",), ramo="main")

    def test_un_valore_che_riprende_quello_di_prima(self):
        self.fermati(("C='gh pr'; C=\"$C merge 5\"; false && C=ls; $C", "C=gh; C+=' pr merge 5'; false && C=ls; eval \"$C\"",
                      "G=ls; G+=git; G+=x; (G=gh); $G pr merge 5"))

    def test_dove_sta_il_valore_del_comando_intero(self):
        self.fermati(f"{scrive}; (C=ls); {usa}" for scrive, usa in (
            ("C=$(echo gh pr merge 5)", "$C"), ("eval \"C='gh pr merge 5'\"", "$C"), ("export Z W C='gh pr merge 5'", "$C"),
            ("if true; then C='gh pr merge 5'; fi", "$C"), ("H=merge; C='gh pr'; C=\"$C $H 5\"", "$C")))
        self.fermati(("sh -c 'C=$(echo gh pr merge 5); (C=ls); $C'", *(forma.replace("@", "B=$(echo main); (B=x); git branch -D $B")
                        for forma in ("sh -c '@'", "eval '@'", "bash <<< '@'", "echo '@' | sh", "sh <<'E'\n@\nE"))))

    def test_ogni_sostituzione_tiene_il_suo_numero(self):
        # lo stesso `$(…)` letto in due modi non si scambia con un altro
        self.fermati(("A=x; for i in 1 2; do echo $(git branch -D $A); A=$(echo main); done",
                      f"C=$(echo ls)\nsh -c 'C=$(mktemp); env $C {P} origin $C'",
                      "(B=$(echo .git/config))\n(C=$(printf merge))\n(A=$(echo gh))\n(C=$(echo .git/config))\n"
                      f"sh -c '$C pr merge 5; B=$(echo gh)'\nenv $A {P} origin $A",))

    def test_un_testo_scoperto_solo_con_un_certo_valore(self):
        self.fermati((f"f() {{ $G {P} origin main; }}; G=ls; C='G=git'; (C=:); eval \"$C\"; f",))

    def test_i_messaggi_non_sono_valori(self):
        self.liberi(("n=$((n+1))\necho \"totale: n=$n, fine (ok)\"\ngit status", "r=1; trap 'r=2; echo $r' EXIT; echo $r",
                     "d=\"$1\"\necho \"cerco (d=$d, r=$r)\"", "d=a; echo \"cartella d=$d/x\"; ls $d",
                     "echo F; grep -v F a; printf %s F; F=/tmp/a; F=/tmp/b; echo x > $F/config",
                     'echo "F=.git/config, poi"; F=/tmp/a; echo x > $F', "F=/tmp/a; echo F=$F/.git/config; echo x > $F",
                     'echo "C=gh pr merge 5"; C=ls; $C', "F=/tmp/a; echo -n X=F; echo x > $F",
                     "F=/tmp/a; declare -x X=F; echo x > $F",
                     f"for n in {' '.join(map(str, range(100)))}; do git log -$n; done", "echo for; echo select", "for f; do git add \"$f\"; done", "for f do git log $f; done", "set -A; ls -v a",
                     "export PATH=/a:$PATH; export PATH=/b:$PATH; git --version"))


class TestIlValoreDentroUnaSostituzione(Base):
    """L'aggiunta del 22/12: il comando intero in un valore, lanciato scrivendo solo il nome dentro `$(…)`."""

    def test_un_valore_scritto_fuori(self):
        for comando in (INVIO, UNISCE):
            self.fermati(f"A='{comando}'; {uso}" for uso in (
                "echo $($A)", "echo `$A`", 'echo "$($A)"', "x=$($A)", "cat <($A)", "cat <<E\n$($A)\nE", "echo $(true; $A)",
                "echo $(${A})", "echo $($A | cat)", "echo ${X:-$($A)}", "echo $(( $($A) ))"))

    def test_un_valore_innocuo_resta_libero(self):
        self.fermati((f"A='{INVIO}'; echo `($A)`", f"A='{UNISCE}'; (A=ls); echo `($A)`"))
        self.liberi(("A='git status'; echo $($A)", "A='ls -l'; x=$($A); echo \"$x\"", "D=docs; n=$(ls $D | wc -l); echo $n"))


class TestIlValoreSpezzatoDallaShell(Base):
    """Giudizio del 23/12: senza virgolette un a capo dentro il valore è uno spazio, e gli altri segni sono lettere."""
    A_CAPO = (f"git {P}\norigin HEAD:main", f"git\n{P} origin HEAD:main", "gh pr\nmerge 5", "gh\n\npr\tmerge \n5",
              "git branch\n-D main", f"\ngit -c x=; {P} origin main", f"git -c x=a&b {P} origin main",
              f"git -c x=(a) {P} origin main", f"git -c x=1|2 {P} origin main", f"git -c ;; {P} origin main")

    def test_dentro_una_sostituzione(self):
        self.fermati(f"C='{c}'; {uso}" for c in self.A_CAPO for uso in (
            "echo $($C)", "echo `$C`", "x=$($C)", "cat <($C)", 'echo "$($C)"', "cat <<E\n$($C)\nE"))

    def test_con_un_valore_cambiato_a_meta(self):
        self.fermati(f"C='{c}'; {scrive}; $C" for c in self.A_CAPO
                     for scrive in ("(C=ls)", "false && C=ls", "C=ls true", "f() { local C=ls; }; f"))

    def test_con_un_valore_solo(self):
        self.fermati(f"C='{c}'; {uso}" for c in self.A_CAPO for uso in (
            "$C", "setsid $C", "env $C", "D=$C; $D", 'D="$C"; $D', "echo $C | sh", "eval $C", "bash <<< $C"))
        self.fermati((f"C=\"$(printf 'git {P}\norigin main')\"; $C", f"setsid $(printf 'git\n{P} origin main')",
                      "git branch $(echo -D main)", "C=$(echo '-D main'); nohup git branch $C",
                      f"# l'amico\nC='git {P}\norigin main'; $C # l'altro", f"C='{P}\norigin main'; setsid git $C",
                      # dopo un'altra variabile usata come comando si continua a guardare
                      f"A='ls a'; $A; C='git {P}\norigin main'; $C"))

    def test_quando_il_nome_arriva_intero_a_un_altra_shell(self):
        self.fermati(f"export C='{c}'; {uso}" for c in self.A_CAPO for uso in (
            "eval '$C'", "sh -c '$C'", 'bash -c "\\$C"', "sh -c 'echo $($C)'", "bash <<< '$C'", "bash <<'E'\n$C\nE",
            "echo '$C' | sh"))
        self.fermati((f"export C=$(printf 'git {P}\norigin main'); sh -c '$C'",))

    def test_una_cartella(self):
        for uso in ("$C", "(C=ls); $C"):
            self.fermati((f"C='cd\n/m'; {uso}; git commit -m a",), ramo_di=lambda c: "main" if c == "/m" else "ai/x")

    def test_fra_virgolette_resta_un_testo(self):
        nota = f"Per: x\n\nMai git {P} diretto.\nIl ramo e main; uso\n"
        self.liberi((f'M="{nota}"; git commit -m "$M"', f'M="{nota}"; gh pr create --base sviluppo --body "$M"',
                     f'M="git {P}\norigin main"; echo "$M"', f'C="cd x\ngit {P} -u origin ai/x\necho main"; eval "$C"'),
                    rami=("ai/x",))
        self.liberi(("F='a.py\nb.py'; git add $F; git status", "F='a\nb'; for f in $F; do echo $f; done",
                     "T='git -C \"$X\" status'; eval \"$T\"", "d=\"$1\"\necho \"cerco (d=$d, r=$r)\"",
                     "T='a\nb'; bash -c 'echo \"$T\"; git status'", "awk '{print $1}' a; F='a;b'; git log $F",
                     "p=\"$p;$f\"; for d in $p $L; do echo $d; done; git status"))

    def test_un_valore_lunghissimo(self):
        self.fermati((f"C='git {'a ' * 15000}'; setsid $C",))


class TestCartelleEFile(Base):
    RAMI = {"/m": "main", "/x": "ai/x"}

    def ramo_di(self, cartella):
        return self.RAMI.get(cartella, "ai/x")

    def test_il_ramo_di_ogni_cartella_possibile(self):
        self.fermati(("D=/m; false && D=/x; cd $D && git commit -m a", "D=/m; (D=/x); cd \"$D\"\ngit commit -m a",
                      "D=/m; (D=/x); git -C \"$D\" commit -m a", "D=/m; (D=/x); eval \"cd $D\"; git commit -m a"),
                     ramo_di=self.ramo_di)
        self.liberi(("D=/x; [ -d /y ] && D=/y; cd $D && git commit -m a",), ramo_di=self.ramo_di)

    def test_i_file_di_git(self):
        self.fermati(("F=.git/config; false && F=/tmp/a; echo x > $F", "D=.git; (D=/tmp); cd $D && echo a > config",
                      "D=.git; f() { local D=/tmp; }; f; echo a | tee $D/config", "F=.git/hooks/pre-push; (F=/tmp/a); rm $F"))
        # un risultato che non si sa leggere conta solo se la shell può averlo tenuto
        self.fermati(("F=$(echo .git/config); (F=/tmp/a); echo x > $F",))
        self.liberi(("F=$(mktemp); F=/tmp/a; echo x > $F", "D=$(mktemp -d); D=/tmp/x; cp a $D/config"))
        self.liberi(("E=/tmp/a; E=/tmp/b; D=$E; echo x > $D/config", "for f in $(ls d); do . $f; done",
                     "F=/tmp/a; [ -f $F ] && F=/tmp/b; echo x > \"$F\"",))


class TestGraffeDentroGraffe(Base):
    def test_si_allargano_come_nella_shell(self):
        for scritta, attese in {
            "{a,b}": ["a", "b"], "{x,{git,no}}": ["x", "git", "no"], "{{a,b},x}y": ["ay", "by", "xy"],
            "a{b,c}{1,2}": ["ab1", "ab2", "ac1", "ac2"], "{{a,b}}": ["{a}", "{b}"], "{a}": ["{a}"], "{a,{b,c}": ["{a,b", "{a,c"],
            "${X}": ["${X}"], "{1..3}": ["{1..3}"], "{,a}b": ["b", "ab"], "a}": ["a}"],
        }.items():
            with self.subTest(scritta=scritta):
                self.assertEqual(mp._graffe_della_shell(scritta), attese)

    def test_il_comando_nascosto(self):
        self.fermati((f"zz {{x,{{git,{P}}}}} origin HEAD:main", f"zz {{{{git,{P}}},origin}} main", "zz {x,{gh,pr}} merge 5",
                      f"zz {{x,{{y,{{git,{P}}}}}}} origin main", f"zz {{{{1..1}},{{git,{P}}}}} origin main",
                      f"T='{{x,{{git,{P}}}}}'; zz $T origin main"))

    def test_troppe_graffe(self):
        tante = ",".join(f"a{i}" for i in range(300))
        self.assertIsNone(mp._graffe_della_shell(f"{{{tante}}}"))
        self.assertIsNone(mp._graffe_della_shell(f"x{{{tante}}}{{a,b}}"))
        self.assertIsNone(mp._graffe_della_shell("{a,b}" + f"{{{tante}}}"))
        self.assertIsNone(mp._graffe_della_shell(f"{{x,{{{tante}}}}}"))
        self.assertIsNone(mp._graffe_della_shell("{" * 100))
        self.fermati((f"zz {{{tante},git,{P}}} origin main",))
        self.liberi((f"zz {{{tante}}}", "echo '" + '{"a":{"b":1},"git":2},' * 60 + "'"))

    def test_il_testo_che_comincia_con_un_trattino(self):
        # provato con programmi finti: con i due trattini parte in zsh, ed era già fermo
        self.fermati((f"zsh -c -- '- {INVIO}'", f"zsh -c -- '-; {INVIO}'"))


class TestTuttiIGiorni(Base):
    def test_comandi_normali_con_un_valore_che_cambia(self):
        self.liberi(("G=git; [ -d .git ] && G=echo; $G status", "R=/a; [ -d $R ] || R=/tmp/b; git -C \"$R\" status",
                     "PY=.venv/bin/python; [ -x \"$PY\" ] || PY=python3; $PY -m unittest tests.test_a; git status",
                     "S=ok; grep -q FAILED a.txt && S=rosso; echo \"prove: $S\"; git log -1",
                     "PR=1; gh pr view $PR; PR=2; gh pr view $PR", "B=a; (B=b); git log --oneline -3 origin/$B",
                     "for b in main sviluppo; do git log -1 origin/$b; done", "T='ls -l'; (T=pwd); echo \"$T\" | sh",
                     "sh -c 'X=$(cat f); git -C \"$X\" status'"))
        self.liberi(("E=0; python3 a.py || E=1; [ $E = 0 ] && git " + P + " -u origin ai/x",), rami=("ai/x",))

    def test_i_conti_non_lanciano_niente(self):
        self.liberi(("i=0; while [ $i -lt 5 ]; do i=$(($i+1)); done; git status", "N=$(ls | wc -l); N=$(($N - 1)); echo $N",
                     "a=$(date +%s); b=$(( $a - 1 )); echo $b"))
        # una parentesi doppia che non è un conto è un comando
        self.fermati((f"G=git; (G=ls); echo $(($G {P} origin main) )", f"G=git; (G=ls); echo $( ($G {P} origin main))",
                      f"G=git; (G=ls); echo $(($G {P} origin main); (true))", f"A='{INVIO}'; echo $(( 1 + $($A) ))",
                      f"G=git; (G=ls); echo $(($G {P} origin main) | (cat))", f"G=git; (G=ls); echo `($G {P} origin main)`"))
        for interno, conto in (("(1 + 2)", True), ("($(ls) * (2 + $x))", True), ("(a) | (b)", False), ("(a; b)", False),
                               ("(echo \"(\"); (echo \")\")", False), ("a", False), ("(a) ", False)):
            self.assertEqual(mp._e_un_conto(interno), conto, interno)

    def test_molti_valori_che_non_nominano_git(self):
        molti = "\n".join(f'T="$T,riga{i}"' for i in range(30))
        self.liberi((f"T=\n{molti}\necho \"$T\"", "for a in 1 2 3 4 5 6 7 8; do for b in 1 2 3 4 5 6 7 8; do "
                     "for c in 1 2 3 4 5 6 7 8; do echo $a $b $c; done; done; done",
                     "\n".join(f"n=v{i}" for i in range(100)) + "\necho $n"))


class TestIlTetto(Base):
    MOLTI = "; ".join(f"(G=a{i})" for i in range(100))

    def test_oltre_il_tetto_e_fermo(self):
        otto = " ".join("1 2 3 4 5 6 7 8".split())
        self.fermati((f"G=git; {self.MOLTI}; $G {P} origin main", f"G=git; {self.MOLTI}; ${{G}}x status",
                      "\n".join(f'T="$T,riga{i},git"' for i in range(30)) + "\nT=a; echo \"$T\"",
                      f"A=g; {self.MOLTI.replace('G=', 'A=')}; B=x; (B=h); $A$B pr merge 5",
                      f"A=g; {self.MOLTI.replace('G=', 'A=')}; B=$(echo h); (B=x); $A$B pr merge 5",
                      f"A=$(echo g); {self.MOLTI.replace('G=', 'A=')}; B=$(echo h); (B=x); $A$B pr merge 5",
                      "\n".join(f'T="$T,riga{i},git"' for i in range(30)) + "\nT=a; a=1; b=1; c=1; echo \"$T\" $a $b $c",
                      f"A=x; {self.MOLTI.replace('G=', 'A=')}; (A=$(echo g)); B=x; (B=$(echo h)); $A$B pr merge 5",
                      f"for a in {otto}; do for b in {otto}; do for c in {otto} git; do $c$a$b x; done; done; done",
                      "; ".join(f"D=/a{i}; (D=/b)" for i in range(100)) + "; cd $D; git status",
                      *(f"cd {d}; " + "; ".join(f"F=/a{i}; (F=/b)" for i in range(100)) + "; echo $F"
                        for d in (".git", "tools/git-hooks")),
                      "".join(f"{v}={i}; " for v in "abcd" for i in range(4)) + "echo $a $b $c $d; " * 300))

    def test_un_valore_per_volta_quando_sono_troppi(self):
        # nessun testo nomina git, ma uno dei valori non si sa leggere: resta fermo come con quel valore da solo
        self.fermati(("; ".join(f"F=/a{i}" for i in range(100)) + '; F="$1"; F=/b; echo x > $F',))

    def test_un_segnaposto_scritto_a_mano(self):
        # `$__annidato7__` è il nome che il guardiano usa dentro di sé: chi lo scrive non lo confonde e non lo rompe
        self.fermati((f"{self.MOLTI}; echo $G $__annidato7__",))
        self.fermati((f"G=git; (G=ls); $G $__annidato0__ {P} origin main",))
        self.liberi(("G=a; (G=b); echo $G $__annidato7__ $(ls)",))

    def test_valori_che_crescono_a_ogni_giro(self):
        with mock.patch.object(mp, "_GIRI_DEI_VALORI", 1):
            self.fermati(("C='A=1'; (C=:); eval \"$C\"; X=\"A=$A$A\"; eval \"$X\"",))

    def test_il_giudizio_resta_veloce(self):
        lunghi = {"tanti valori": ((300, 3000), lambda n: "G=git; " + "G=ls; " * n + "$G status"),
                  "tante graffe aperte": ((2000, 20000), lambda n: "zz " + "{" * n),
                  "tante graffe annidate": ((100, 1000), lambda n: "zz " + "{a,{b,c}} " * n),
                  "tanti usi": ((10, 40), lambda n: "".join(f"{v}={i}; " for v in "abcd" for i in range(4))
                                + "echo $a $b $c $d; " * n),
                  "valori che si chiamano a vicenda": ((20, 200), lambda n: "A=$B; B=$A; A=x$B; B=y$A; " * n + "echo $A $B"),
                  "una nota che cresce": ((50, 500), lambda n: "O=\"$O riga\"; echo \"$O\"; " * n)}
        for nome, (misure, testo) in lunghi.items():
            with self.subTest(caso=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, misure,
                                   mp._blocchi_della_shell.cache_clear)


if __name__ == "__main__":
    unittest.main()
