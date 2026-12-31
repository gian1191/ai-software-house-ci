"""Ordine G80e (sessione L382): il guardiano dei rami principali sa quale cartella e quale valore usa davvero un comando.

Due parti. Un valore preso con qualcosa in più dopo il nome fra le graffe, o diviso con un segno scelto dal comando: il
guardiano prova quello che la shell gli darebbe. E un `cd` scritto dentro un blocco, che può non partire o partire più volte:
restano possibili tutte le cartelle. Qui si chiede solo il giudizio al guardiano: niente si lancia.
"""
import contextlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
UNISCE = "gh pr merge 5"
SALVA = "git commit -m x"


class Base(unittest.TestCase):
    ramo_di = None
    solo_i_valori = False  # i comandi fermi lo sono già per i valori calcolati, senza i testi tagliati (`_gemelli`)

    def fermati(self, comandi, ramo="ai/x"):
        gemelli = mock.patch.object(mp._Espansioni, "_gemelli", lambda _: []) if self.solo_i_valori else contextlib.nullcontext()
        for c in comandi:
            with self.subTest(comando=c), gemelli:
                risposta = mp.decidi(c, ramo, self.ramo_di)
                self.assertIsNotNone(risposta, c)
                self.assertEqual(risposta[0], "blocca", c)

    def liberi(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(comando=c):
                self.assertIsNone(mp.decidi(c, ramo, self.ramo_di), c)


class TestIlComandoInUnValore(Base):
    """Il comando intero in un valore, usato con qualcosa in più dopo il nome."""

    solo_i_valori = True

    CON_ALTRO = ("${C:-ls}", "${C-ls}", "${C:=ls}", "${C=ls}", "${C?}", "${C:?no}", "${C%x}", "${C%%x}", "${C#x}", "${C##x}",
                 "${C//x/y}", "${C/x/y}", "${C/#x/y}", "${C/%x/y}", "${C:0}", "${C:0:99}", "${C^}", "${C,}", "${C@E}", "${C[0]}",
                 "${C[@]}", "${C:-$X}", '${C:-"ls"}', "${C%$X}", "${Z:-${C:-ls}}", "${(z)C}", "${C:-$(ls)}")
    POSTI = ("@", "echo $(@)", "x=$(@)", "echo `@`", "setsid @", "env @", "if true; then @; fi", "f() { @; }; f", "@ | cat", "true && @",
             "(@)", "{ @; }", "cat <<E\n$(@)\nE", "command @", 'D="@"; $D', "echo ${Q:-$(@)}")

    def test_ogni_espansione(self):
        self.fermati(f"C='{c}'; {e}" for c in (INVIO, UNISCE) for e in self.CON_ALTRO)

    def test_ogni_posto(self):
        self.fermati(f"C='{UNISCE}'; {posto.replace('@', e)}" for posto in self.POSTI for e in ("${C:-ls}", "${C%x}"))

    def test_come_si_scrive_il_valore(self):
        self.fermati(scrive.replace("@", UNISCE) + "; ${C:-ls}" for scrive in (
            'C="@"', "export C='@'", "A='@'; C=$A", "f() { C='@'; }; f", "C=$(echo @)", "read -r C <<< '@'", "C='@'; readonly C"))

    def test_un_valore_che_l_espansione_cambia(self):
        self.fermati(f"X=x; {c}" for c in (
            f"C='x{INVIO}'; ${{C#x}}", f"C='x{INVIO}'; ${{C#$X}}", f"C='zzx{INVIO}'; ${{C##*x}}", f"C='x{INVIO}'; ${{C#$(cat f)}}",
            f"C='x{INVIO}'; ${{C#[!a]}}", f"C='{INVIO}x'; ${{C%x}}", f"C='{INVIO}xzz'; ${{C%%x*}}", f"C='{INVIO}xzz'; ${{C%x??}}",
            f"C='gi@t {P} origin main'; ${{C/@}}", f"C='gi@t {P} or@igin main'; ${{C//@/}}", f"C='it {P} origin main'; ${{C/#/g}}",
            f"C='git {P} origin mai'; ${{C/%i/in}}", f"C='xx{INVIO}'; ${{C:2}}", f"C='xx{INVIO}'; ${{C:$N}}", f"C='{INVIO}zz'; ${{C:0:{len(INVIO)}}}",
            f"C='{UNISCE.upper()}'; ${{C,,}}", f"C='{UNISCE.upper()}'; ${{(L)C}}", f"C='{UNISCE.upper()}'; ${{C:l}}", "C='g\\x68 pr merge 5'; ${C@E}",
            f"C='xx{INVIO}'; eval \"${{C[3,-1]}}\"", f"C='xx{UNISCE}'; eval \"${{C[3,{len(UNISCE) + 2}]}}\"", f"C='xx{INVIO}'; eval \"${{C:s/xx//}}\"",
            "C='gh_pr_merge_5'; ${C//_/ }", f"C='xx{UNISCE}'; C=${{C#x}}; C=${{C#x}}; $C", f"C='x{UNISCE}'; D=${{C#x}}; E=${{D:-ls}}; $E",
            f"C='x{UNISCE}'; ${{${{C#x}}:-ls}}", f"C='{UNISCE}'; ${{C#[}}",
            f"C='zxgit {P} -o x origin HEAD:main'; ${{C#*x}}", f"C='gi@t {P} origin main'; eval \"${{C:s/@//}}\"",
            f"C='{UNISCE}'; ${{C#[z-a]}}", f"C='{UNISCE}'; ${{C/*a*b*c*d/x}}"))

    def test_solo_un_pezzo_del_comando(self):
        self.fermati((f"C=git; ${{C:-ls}} {P} origin HEAD:main", f"C={P}; git ${{C%x}} origin HEAD:main", f"C=xmain; git {P} origin HEAD:${{C#x}}",
                      f"S='{P} origin main'; git ${{S:-status}}"))

    def test_un_nome_che_porta_a_un_altro(self):
        self.fermati((f"N=C; C='{INVIO}'; ${{!N}}", f"N=$(cat f); C='{INVIO}'; ${{!N}}", f"N=C; C='{UNISCE}'; eval \"${{(P)N}}\"",
                      f"declare -n R=C; C='{UNISCE}'; ${{R:-ls}}", f"declare -n R=C; A='{UNISCE}'; C=$A; $R",
                      f"A='x{INVIO}'; C=$A; ${{C#x}}", f"C='{INVIO}/x'; ${{C%/x}}", f"C='xx{INVIO}'; ${{=C[3,-1]}}", f"C='xx{INVIO}zz'; ${{=C[3,-3]}}"))

    def test_i_valori_dati_a_set_e_a_read(self):
        self.fermati((f"set -- '{UNISCE}'; $1", f"set -- '{UNISCE}'; ${{1:-ls}}", f"set a '{UNISCE}'; $2",
                      f"read -r A <<< '{UNISCE}'; ${{A:-ls}}", f"C='{UNISCE}'; setsid ${{@:-$C}}"))

    def test_resta_libero(self):
        self.liberi(("C='git status'; ${C:-ls}", "B=ai/x; git log ${B:-main}", "ls | eval ${PAGER-more}", 'eval "${X%y}"',
                     'f="${1:-a.txt}"; git add "${f%/}"',
                     "h=${h:-HEAD}\nh=$(git symbolic-ref -q \"$h\")\nh=${h:-$(git show-ref \"$h\" | cut -d' ' -f2)}\nh=${h:-$(git rev-parse \"$h\")}",
                     'a="$(git ls-files)"\n[ -z "$a" ] || echo "file (${a% })"', "echo ${#C} ${C ? 1 : 2} ${", "git log ${A:-" + "a" * 3000 + "}"))

    def test_senza_la_lettura_nuova_passano(self):
        with mock.patch.object(mp, "_con_le_espansioni", lambda *_: None):
            self.liberi((f"C='{INVIO}'; ${{C:-ls}}", "IFS=_; C=gh_pr_merge_5; $C", f"set -- '{UNISCE}'; $1"))

    # chi riceve un testo fra virgolette e lo lancia, subito o più tardi
    LANCIANO = ("trap '@' EXIT", "flock l -c '@'", "flock l -c \"@\"", "runuser -c '@'", "watch '@'", "ssh h '@'", "zz '@'")

    def test_un_testo_fra_virgolette_che_altri_lanciano(self):
        self.fermati(x.replace("@", t) for x in self.LANCIANO for t in (
            f"${{C:-git}} {P} origin HEAD:main", f"${{C:-git {P}}} origin HEAD:main", "rm -f ${x:-.git/hooks/pre-push}",
            "rm -f $t ${x:-.git/hooks/pre-push}", "echo x > ${x:-.git/hooks/pre-push}"))

    def test_un_file_ignoto_in_quel_testo_resta_libero(self):
        self.liberi(x.replace("@", t) for x in (*self.LANCIANO, "git commit -m '@'", "log \"@\"") for t in (
            "rm -f $t ${x:-}", "rm -f ${x:-}", "kill $p; rmdir ${x%/}", "cat $t ${x:-y} > $l", "echo ${x##*/} >> $l"))
        self.liberi(("trap \"rm -f $tmpcontrol ${tmptestscontrol:-}\" EXIT",
                     "trap 'rm -rf \"$LOCK\" \"${FIDATA:-}\" \"${IMPORT:-}\"' EXIT  # a ogni uscita"))

    def test_un_file_ignoto_solo_li_e_solo_se_non_dice_niente(self):
        self.fermati(("trap 'rm -f $t/pre-push ${x:-}' EXIT", "trap 'echo a > $d/config ${x:-}' EXIT", "sh -c 'rm -f $t'",
                      "trap 'rm ${x:-}' EXIT; rm $t"))

    def test_senza_virgolette_non_vale(self):
        stato = {"variabili": {"e": "b"}, "espansioni": {"e": {}}, "nude": set()}
        self.assertTrue(mp._espansa_fra_virgolette("rm $t ${e}", stato))
        self.assertFalse(mp._espansa_fra_virgolette("rm $t", stato))
        self.assertFalse(mp._espansa_fra_virgolette("rm $t ${e}", {**stato, "nude": {"e"}}))
        self.assertFalse(mp._espansa_fra_virgolette("rm ${e}", {"variabili": {"e": "b"}}))

    def test_dopo_il_testo_fra_virgolette_si_torna_severi(self):
        stato = {**mp._stato_nuovo("", "ai/x", None, None), "variabili": {"e": "b"}, "espansioni": {"e": {}}, "nude": set()}
        visti = []
        with mock.patch.object(mp, "_decidi", lambda *a: visti.append(a[1]["fra_virgolette"])):
            mp._parole_lette(["trap", "rm $t ${e}", "EXIT"], stato, 0)
        self.assertEqual((visti, stato["fra_virgolette"]), ([True, True], False))

    def test_i_valori_sciolti_hanno_un_tetto(self):
        valori = {"a": [f"a{i}" for i in range(200)]}
        with mock.patch.object(mp, "_valori_letti", lambda nome, _: (valori[nome], True)):
            sciolti = mp._valori_sciolti("$a", {"scritti": valori}, None)
        self.assertEqual(len(sciolti), mp._TETTO_VALORI + 1)

    def test_anche_la_lettura_delle_strade_vede_le_espansioni(self):
        with mock.patch.object(mp, "_giudica_le_strade", lambda testo, *_: ("blocca", "x") if "espansa__" in testo else None):
            self.fermati(("ls ${C:-b}",))
            self.liberi(("ls $C",))

    def test_troppe_espansioni_nel_dubbio_ferme(self):
        self.fermati(("".join(f"x=${{x%a{i}}}; " for i in range(60)) + "git status",
                      f"for A in {' '.join(f'a{i}' for i in range(40))} git; do D=1; (D=2); B=\"$A$D\"; ${{B#git}} {P} origin main; done"))
        self.liberi(("".join(f"a{i}=${{a{i}:-{i}}}; " for i in range(200)) + "git status",))

    def test_i_testi_lunghi(self):
        for pezzo in ("ls ${a:-b}\n", "x=${y%z}; ", "cd a; "):
            controlla_il_tempo(self, lambda testo: mp.decidi(testo + "git status", "ai/x"), lambda n, pezzo=pezzo: pezzo * n, (300,))


class TestUnValoreCheNonSiVedeScrivere(Base):
    """La variabile la riempie un comando che non si calcola (`while read`, `$REPLY`, una pipe): si prova con i testi scritti nel
    comando, tagliati come dice l'espansione. `@` è il testo, `E` l'espansione."""

    MODI = (("C", "while read C; do E; done <<< '@'"), ("C", "while read -r C; do E; done <<K\n@\nK"), ("C", "echo '@' | while read C; do E; done"),
            ("C", "echo @ | { read C; E; }"), ("C", "while read C; do E; done < <(echo '@')"), ("REPLY", "read <<< '@'; E"),
            ("MAPFILE[0]", "mapfile -t <<< '@'; E"), ("OPTARG", "getopts a: o -a '@'; E"), ("OPTARG", "set -- -a '@'; getopts a: o; E"),
            ("_", "true '@'; E"), ("a", "set -- '@'; for a; do E; done"), ("a", "set -- ls '@'; for a in \"$@\"; do E; done"),
            ("a", "f() { for a; do E; done; }; f '@'"), ("0", "bash -c 'E' '@'"), ("1", "bash -s -- '@' <<< 'E'"), ("1", "echo 'E' | sh -s -- '@'"),
            ("1", "echo '@' | xargs -d '\\n' sh -c 'E' _"), ("1", "find . -exec sh -c 'E' _ '@' \\;"), ("1", "set - '@'; E"), ("b", "read a b <<< 'k @'; E"),
            ("C", "C=$(cat <<< '@'); E"), ("C", "C=$(echo '@' | cat); E"), ("C", "C=$(cat <<K\n@\nK\n); E"), ("C", ": \"${C=@}\"; E"), ("C", ": ${C:=@}; E"),
            ("C", "declare -n R=C; R='@'; E"), ("C", "print -rv C -- '@'; E"), ("C", "print -v C '@'; E"), ("C", "C=${ echo @; }; E"), ("C", "C=${| REPLY='@'; }; E"))

    def in_ogni_modo(self, testo, espansione):
        return [modo.replace("E", espansione.replace("C", nome)).replace("@", testo) if '"$@"' not in modo else
                modo.replace("E", espansione.replace("C", nome)).replace("'@'", f"'{testo}'") for nome, modo in self.MODI]

    def test_ogni_modo_di_riempirla(self):
        for comando in (UNISCE, INVIO):
            self.fermati(self.in_ogni_modo(comando, "${C:-ls}") + self.in_ogni_modo(comando, "${C%zz}"))
            self.fermati(self.in_ogni_modo("x" + comando, "${C#x}") + self.in_ogni_modo("x" + comando, "${C:1}"))

    def test_ogni_taglio(self):
        self.fermati(f"while read C; do {e}; done <<< '{t}'" for t, e in (
            (f"x{INVIO}", "${C#$X}"), (f"x{INVIO}", "${C:n}"), (f"{INVIO}/x", "${C%/x}"), (f"{INVIO}/x", "${C%$X}"), (f"{INVIO}/x", f"${{C::{len(INVIO)}}}"),
            (f"{INVIO}/x", "${C:0:n}"), (f"xy{INVIO}", "D=${C#x}; ${D#y}"), (f"x y {INVIO}", "${C#* * }"), ("h pr merge 5", "${C/h/g&}"),
            (f"xz{INVIO}", "${C/$X/$Y}"), (f"a; x{UNISCE}", "${C#*x}"), (f"{UNISCE}", "${D:-${C%x}}"), (UNISCE.upper(), "${C,,}")))
        self.fermati((f"echo k 'x{UNISCE}' z | {{ read a C; ${{C#x}}; }}", f"echo a b x{UNISCE} | cut -d' ' -f3- | {{ read C; ${{C#x}}; }}"))

    def test_quello_che_un_modello_ha_preso(self):
        self.fermati(f"[[ '{t}' =~ {m} ]]; {e}" for t, m in ((f"x{UNISCE}", "x(.*)"), (UNISCE, ".*"))
                     for e in ("${BASH_REMATCH[1]}", "${BASH_REMATCH[1]:-ls}", "eval \"${match[1]}\"", "$BASH_REMATCH"))

    def test_l_ultima_parola_e_l_ultimo_argomento(self):
        self.fermati((f"true '{UNISCE}'; $_", f"set -- ls '{UNISCE}'; ${{!#}}", f"${{| REPLY='{UNISCE}'; }}", f"C=${{ echo x{UNISCE}; }}; ${{C#x}}",
                      f"C=${{ {{ echo x{UNISCE}; }}; }}; ${{C#x}}"))

    def test_dopo_shift(self):
        self.fermati(modo.replace("@", UNISCE) for modo in (
            "set -- a '@'; shift; $1", "set -- a 'x@'; shift; ${1#x}", "set -- a b c '@'; shift 2; ${2:-ls}",
            "set -- ls 'x@'; while [ $# -gt 0 ]; do ${1#x}; shift; done", "f() { shift; ${1#x}; }; f a 'x@'"))
        self.liberi((f"set -- '{UNISCE}' ls; shift 0; ls $2", f"set -- a '{UNISCE}'; ${{1:-ls}}", "f() { shift; git add \"$1\"; }; f a b"))

    def test_diviso_con_un_segno_scelto(self):
        self.fermati((f"IFS=: read a C <<< 'k:x{UNISCE}'; ${{C#x}}", f"while IFS=, read a C b; do ${{C#x}}; done <<< 'k,x{UNISCE},z'"))

    def test_quello_che_stampa_un_comando_che_non_si_calcola(self):
        for scrive in ("C=$(rev f)", "C=`tr a b < f`", "C=$(which git)", "C=$(command -v python3; cat f)"):
            self.fermati(f"{scrive}; {usa.replace('@', e)}" for e in ("${C:-ls}", "${C#x}") for usa in (
                "@", "env @", "x=$(@)", "eval \"@\"", "sh -c \"@\"", "/bin/bash -c @", "source @", ". \"@\""))
            self.liberi(f"{scrive}; {usa}" for usa in ("ls ${C:-ls}", "\"${C:-ls}\" x.py", "echo \"${C#x}\"", "${C:+ls} x", "${D:-ls}"))
        self.fermati(("C='$__annidato99__'; ${C:-ls}",))
        self.liberi(f"P=$({cerca}); ${{P:-python3}} x.py; git status" for cerca in (
            "command -v python3", "which python3 python 2>/dev/null", "type -P python3 || echo python", "command -v py 2> /dev/null || true"))

    def test_i_numeri_di_un_taglio(self):
        self.fermati((f"C='x{UNISCE}'; let i=1; ${{C:i}}", f"n=25; C='{INVIO}xxxx'; ${{C:0:n}}", f"C='{INVIO}xxxx'; ${{C::-4}}",
                      f"C='{INVIO}xxxx'; ${{C::{len(INVIO)}}}", "C='h pr merge 5'; ${C/h/g&}", "C='h pr merge 5'; ${C/h*p/g&}"))

    def test_senza_i_testi_tagliati_passano(self):
        with mock.patch.object(mp._Espansioni, "_gemelli", lambda _: []):
            self.liberi((f"while read C; do ${{C#x}}; done <<< 'x{UNISCE}'", f"read <<< 'x{UNISCE}'; ${{REPLY#x}}"))

    def test_resta_libero(self):
        self.liberi(("while read -r f; do git add \"${f%.py}.md\"; done < elenco", f"while read f; do echo \"${{f#x}}\"; done <<< 'x{UNISCE}'",
                     "git diff --name-only | while read f; do ls ${f%/*}; done; git commit -m 'xgit commit'", "mkdir -p a/b; cd $_; git status",
                     f"read C; ls ${{C#x}}; git {P} origin ai/x", "for a; do git add ${a#./}; done", "[[ $b =~ ^ai/(.*) ]] && git log ${BASH_REMATCH[1]}",
                     "awk '{ print $1 }' f | sort; print -v; for a", "echo '${ a' '${|'; git log", "echo ${b ${ ls; }; git log", "getopts ab o; git log ${OPTARG:-x}",
                     "S=\nwhile getopts s: o; do\nif [ \"$S\" = A -o \\( \"$OPTARG\" = A \\) ]; then ls; fi; done\nshift $(expr $OPTIND - 1)\nm=\"${m}${m:+ }${n%%/*}\""))

    def test_troppi_tagli_nel_dubbio_fermi(self):
        tagli = "".join(f"echo ${{C#{i}}}; " for i in range(40))
        molti, pochi = tagli + "echo '" + "\n".join(f"{i}git {P} a" for i in range(40)) + "'", "echo ${C#x}; echo 'xgit commit'"
        self.fermati((molti, "".join(f"echo ${{C#{i}}}; " for i in range(200)) + "ls " * 1500 + "git log"))
        self.assertEqual([mp._Espansioni(c, []).troppi for c in (molti, pochi)], [True, False])
        self.liberi((pochi, tagli + "git log"))

    def test_i_testi_lunghi(self):
        for c in (f"for i in a b c; do cd $i; echo ${{C#x}} ${{C%y}} ${{C:1}} ${{C:2}}; done; @echo 'xaa{SALVA} y'",
                  "C='git " + "a " * 3000 + "'; ${C%$(x)}; @git status", "C=${ @git status", "@git status; true ${a:-b}"):
            controlla_il_tempo(self, lambda testo: mp.decidi(testo, "ai/x"), lambda n, c=c: c.replace("@", "echo ${C#x}; " * n), (25,))


class TestOgniPezzoServe(Base):
    """Per ogni pezzo del rimedio, il comando più corto che cambia giudizio se quel pezzo manca."""

    ramo_di = staticmethod(lambda cartella: "main" if "m" in cartella.split("/") else "ai/y" if "l" in cartella.split("/") else "ai/x")
    FERMI = tuple(c.replace("@", UNISCE) for c in (
        "C=$(printf 'x%s' 'x@'); ${C#xx}", f"true 'x{INVIO}'; ${{_#x}}", "C='x@'; bash <<E\n${C#x}\nE", "C='x@'; printf '%s\\n' \"${C#x}\" | sh",
        "set -- ls 'x@'; for i in 1 2; do D=${!i}; ${D#x}; done", "declare -n R=C; R='@/x'; ${C::13}", "C='x@'; case ${C#x} in *) ${C#x};; esac",
        "C=$(rev f); x=$(${C#x})", "set '@'; $1", "C=\"x=@\"; ${C#*=}", "C=\"x/y/@\"; ${C#*/*/}", "C=abcgh; ${C:(-2)} pr merge 5", "C=\"x@\"; ${C#\\x}",
        "C='{} pr merge 5'; ${C/\\{\\}/gh}", "C='x@'; ${C:${#X}+1}", "C='x@'; echo ${#C} ${C#x}; ${C#x}", "${| REPLY='@'; }", "f() { ${C:-@}; }; f",
        f"C=$(rev f); cd ${{C#x}}; {SALVA}", f"cd m; {{ {{ ls; cd ../l; }}; }} | cat; {SALVA}", f"cd m; false &&\n{{ ls\ncd ../l\n}}; env {SALVA}",
        f"cd m; ((1)) || {{ ls; cd ../l; }}; env {SALVA}", f"cd l; for D in ../l; do cd $D; done; cd ../m; env {SALVA}"))
    LIBERI = ("cmd=(git status); echo \"${cmd[0]}\"", "commands=(\"git status\" \"npm test\"); for c in \"${commands[@]}\"; do echo \"$c\"; done",
              "C=$(rev f); git status; \"${C:-ls}\"", "C=$(rev f); trap \"${C#x}\" EXIT", f"cd l; case x in b) ls; cd ../l;& esac; env {SALVA}")

    def test_i_fermi_e_i_liberi(self):
        self.fermati(self.FERMI)
        self.liberi(self.LIBERI)

    def test_i_valori_bastano_da_soli(self):
        with mock.patch.object(mp._Espansioni, "_gemelli", lambda _: []):
            self.fermati((f"read C <<< 'x{UNISCE}'; eval \"${{C#x}}\"", "read C <<< $'\\x78\\x67\\x68 pr merge 5'; ${C#x}", f"C=`echo x{UNISCE}`; ${{C#x}}",
                          f"C='x{INVIO}x'; B=${{C#x}}; ${{B%x}}"))

    def test_quando_non_si_trova_la_fine_si_ferma(self):
        for pezzo in ("${", "${a:-b} "):  # nel secondo ogni espansione si chiude, e si conta lo stesso
            lette = mp._Espansioni("", [])
            lette.da_cercare = 10
            lette._riscrivi(pezzo * 40, False)
            self.assertLessEqual(lette.da_cercare, 0)


class TestUnModello(Base):
    """Che cosa toglie un modello (`${C#[0-9]*}`) si calcola come fa la shell."""

    solo_i_valori = True

    DAVANTI = (("1", "[[:digit:]]"), ("A", "[[:upper:]]"), ("q", "[[:lower:]]"), ("1", "[[:alnum:]_]"), (",", "[[:punct:]]"), ("1", "[!a-z]"),
               ("1", "[^a-z]"), ("]", "[]x]"), ("-", "[a-]"), ("[", "[[]"), ("x", "[[=x=]]"), ("x", "[[:strana:]x]"), ("x1", "x*[0-9]"),
               ("xaxbxc", "x*x*x*c"), ("xZabcd", "x*Z*b*c*d"), ("x", "@(x|y)"), ("xx", "+(x)"), ("x", "'x'"), ("*", "\\*"), ("*", "'*'"),
               ("*", '"*"'), ("^", "[\\^]"), ("|", "'|'"), ("é", "?"), ("_", "$'\\x5f'"), ("z", "[z-a]"))

    # in mezzo a `gh pr merge 5` questi tolgono un'altra lettera, e il comando non parte
    PRENDE_ANCHE_ALTRO = ("[[:lower:]]", "[[:alnum:]_]", "[!a-z]", "[^a-z]", "x*[0-9]", "?", "[z-a]")

    def test_davanti_e_dietro(self):
        self.fermati(f"C='{p}{UNISCE}'; {e.replace('M', m)}" for p, m in self.DAVANTI for e in ("${C#M}", "${C##M}", "${C/#M}"))
        self.fermati(f"C='git {P} origin HEAD:main{p}'; {e.replace('M', m)}" for p, m in self.DAVANTI for e in ("${C%M}", "${C%%M}", "${C/%M/}"))

    def test_in_mezzo(self):
        self.fermati(f"C='gh pr m{p}erge 5'; {e.replace('M', m)}" for p, m in self.DAVANTI for e in ("${C/M}", "${C//M/}")
                     if m not in self.PRENDE_ANCHE_ALTRO)
        self.fermati(("C='gh pr merXaYge 5'; ${C/X*Y}", "C='gXaYh pr mXbYerge 5'; ${C//X?Y/}", "C='gX/Yh pr merge 5'; ${C/X\\/Y/}",
                      f"C='git {P} origin HEAD~main'; ${{C/\\~/\\:}}", f"C='git {P} origin HEAD~main'; ${{C/'~'/':'}}"))

    def test_tolto_tante_volte(self):
        for quante in (4, 5, 9):
            valore = "x" * quante + UNISCE
            self.fermati((f"C='{valore}'; {'C=${C#x}; ' * quante}$C", f"C='{valore}'; for i in {'1 ' * quante}; do C=${{C#x}}; done; $C",
                          f"C='{valore}'; while [ \"$C\" != \"${{C#x}}\" ]; do C=${{C#x}}; done; $C"))

    def test_come_lo_calcola(self):
        def prende(modello, valore, rovescio=False):
            return mp._Modello(modello, rovescio).prende(valore)

        self.assertEqual(prende("a*b", "aXbXbX"), (3, 5))
        self.assertEqual(prende("a*", "aXb"), (1, 3))
        self.assertEqual(prende("a*b*c", "aXbXcXcX"), (5, 7))
        self.assertEqual(prende("a*b", "bXa", True), (3, 3))
        self.assertIsNone(prende("a*b", "bXa"))
        self.assertIsNone(prende("z", "abc"))
        cambia = mp._Modello("x*y").cambia
        self.assertEqual((cambia("axbycxdy!", "-", 1), cambia("abc", "-", 0)), ("a-!", "abc"))
        self.assertEqual(mp._Modello("").cambia("abc", "-", 0), "abc")
        self.assertEqual(mp._Modello("*").cambia("abc", "-", 0), "-")
        self.assertEqual(mp._Modello("a").cambia("aba", "-", 1), "-ba")

    def test_un_modello_che_non_si_legge(self):
        self.fermati((f"C='x{UNISCE}'; ${{C#$X}}", f"C='git {P} origin HEAD:mainx'; ${{C%$X}}", f"C='gh pr merxge 5'; ${{C/@(x|y)/}}"))
        self.liberi(("f=docs/a.md; echo ${f/@(x|y)/}", "f=docs/a.md; cat ${f#$X} ${f%$X}"))

    def test_i_testi_lunghi(self):
        lungo = "ab " * 2100
        for c in (f"C='{lungo}'; ${{C#*a*b*z}}", f"C='{lungo}'; echo \"${{C#x}}\"", "echo " + "${" * 3000, "echo " + "${a:-" * 800 + "}" * 800):
            controlla_il_tempo(self, lambda testo, c=c: mp.decidi(c + testo, "ai/x"), lambda n: "; git status" * n, (1,))
        self.fermati((f"C='{UNISCE}'; ${{C:-{'a' * 4000}}}", f"C='x{UNISCE}{' ' * 4000}'; ${{C#x}}", "echo " + "${" * 6000 + "; git status",
                      f"C='{lungo}'; ${{C#x}}; git status"))
        self.liberi((f"C='{lungo}'; echo \"${{C#x}}\"; git status",))


class TestUnElenco(Base):
    """Il comando in un elenco di valori, o fra gli argomenti di una funzione o di `sh -c`."""

    solo_i_valori = True

    def test_ogni_modo_di_scriverlo(self):
        elenchi = (f"A=(ls '{UNISCE}')", f"declare -a A=(ls '{UNISCE}')", f"A=(ls); A+=('{UNISCE}' '{UNISCE}')", f"A=([1]='{UNISCE}')", f"A[1]='{UNISCE}'",
                   f"declare -A A; A[1]='{UNISCE}'", f"set -A A -- ls '{UNISCE}'", f"A=(\n  ls  # una nota (con parentesi)\n  '{UNISCE}'\n)")
        usi = ("${A[1]}", "${A[1]:-ls}", "${A[1]%x}", "${A[-1]}", "${A[$i]}", "C=${A[1]}; $C", '"${A[@]:1}"', 'for c in "${A[@]}"; do $c; done',
               'for c in "${A[@]}"; do ${c:-ls}; done')
        self.fermati(f"{elenco}; {uso}" for elenco in elenchi for uso in usi)
        self.fermati((f"A=('{UNISCE}'); $A", f"A=([1]='x{UNISCE}'); ${{A[1]#x}}", f"A=('xx{UNISCE}'); for c in \"${{A[@]#x}}\"; do ${{c#x}}; done"))

    def test_ogni_parola_cambiata(self):
        usi = ('"${@#x}"', "${@#x}", "${*#x}", '"${@/x/}"', "${@##*x}")
        self.fermati(f"A=(xgh xpr xmerge x5); {uso.replace('@', 'A[@]').replace('*#', 'A[*]#')}" for uso in usi)
        self.fermati(modo.replace("@@", uso) for uso in usi for modo in (
            "set -- xgh xpr xmerge x5; @@", "f() { @@; }; f xgh xpr xmerge x5", "function f { @@; }; f xgh xpr xmerge x5",
            "sh -c '@@' _ xgh xpr xmerge x5"))

    def test_gli_argomenti(self):
        for n in (1, 2, 10, 12):
            valori = "a " * (n - 1) + f"'{UNISCE}'"
            self.fermati(modo.replace("@", uso) for uso in (f"${{{n}}}", f"${{{n}:-ls}}", f"${{{n}#x}}") for modo in (
                f"set -- {valori}; @", f"f() {{ @; }}; f {valori}", f"bash -c '@' _ {valori}"))
        self.fermati((f"C='x{UNISCE}'; f() {{ ${{1#x}}; }}; f \"$C\"",))

    def test_printf_e_conti(self):
        self.fermati((f"printf -v C '%s' '{UNISCE}'; $C", f"printf -vC '%s' '{UNISCE}'; ${{C:-ls}}", "printf -v C 'gh pr %s 5' merge; $C",
                      f"C='xx{UNISCE}'; echo ${{Q:-$(${{C:$((1+1))}})}}"))

    def test_resta_libero(self):
        self.liberi(("files=(a b); git add \"${files[@]}\"", "files=(a b); git diff -- \"${files[@]:0:1}\"",
                     "f() { git log \"$1\"; }; f main", "f() { git add \"${@:2}\"; }; f x a b", "printf -v D '%s' docs; ls \"$D\"",
                     "for f in a.py b.py; do g=${f%.py}; git add \"$g.md\"; done", "A=(a b); for f in \"${A[@]}\"; do git show HEAD:$f; done",
                     "printf -v N '%d' 3; echo $N", "A=(" + " a" * 80 + "); echo ${A[1]}"))


class TestUnSegnoSceltoPerDividere(Base):
    solo_i_valori = True

    def test_il_segno_e_scritto(self):
        for scrive in ("IFS=@", "IFS='@'", 'IFS="@"', "IFS=$'@'", "IFS=\\@", "export IFS=@", "S=@; IFS=$S", "IFS=@$IFS", "IFS=${Q:-@}",
                       "for IFS in @; do :; done", "read -r IFS <<< '@'", "printf -v IFS %s '@'", "IFS=$S", "IFS=$(cat f)"):
            for usa in ("C=gh@pr@merge@5; $C", "$(echo gh@pr@merge@5)", "C=gh@pr@merge@5; eval $C", "set -- gh@pr@merge@5; $1",
                        "f() { $1; }; f gh@pr@merge@5", "P=pr@merge@5; gh $P"):
                self.fermati((f"{scrive}; {usa}",))

    def test_chi_divide_da_se(self):
        self.fermati(("echo gh_pr_merge_5 | xargs -d _ env", "xargs -d'_' env <<< gh_pr_merge_5", "xargs --delimiter=_ env <<< gh_pr_merge_5",
                      "C=gh_pr_merge_5; ${(s:_:)C}", "IFS=_ read -ra A <<< 'gh_pr_merge_5'; \"${A[@]}\"",
                      "mapfile -t -d ';' A <<< 'gh;pr;merge;5'; \"${A[@]}\"", "IFS=x; C=ghxprxmergex5; ${C}",
                      "read -r IFS <<< 'z'; C=ghzprzmergez5; $C", "IFS=${Q:-@}; C=git@branch@-D@main; $C", "IFS='_'; f() { $1; }; f 'git_branch_-D_main'"))
        self.assertEqual(mp._separatori("IFS=@$IFS; $C"), [frozenset("@")])

    def test_resta_libero(self):
        self.liberi(("while IFS= read -r f; do git add \"$f\"; done < elenco", "IFS=,; for f in a,b; do git log $f; done",
                     "IFS=/ read -r a b <<< feature/x; git log $a", f"IFS=/; B=ai/x; git {P} origin ai/x", "IFS=$'\\n'; git status",
                     "node <<'E'\nx('process').run('gh', ['a' , 'name=x'])\nE"))


class TestIlCdCheForseNonParte(Base):
    """`m` è su main, `l` su un ramo di lavoro; si parte da una cartella di lavoro."""

    @staticmethod
    def ramo_di(cartella):
        pezzi = cartella.split("/")
        return "main" if "m" in pezzi else "ai/y" if "l" in pezzi else "ai/x"

    NON_PARTE = ("false && { ls; @; }", "true || { ls; @; }", "if false; then ls; @; fi", "if a; then ls; elif b; then ls; @; fi",
                 "if a; then ls; else ls; @; fi", "while false; do ls; @; done", "until true; do ls; @; done", "for i in; do ls; @; done",
                 "case a in b) @;; esac", "case a in (b) ls; @;; esac", "case a in b) ls;; c) ls; @;; esac", "f() { ls; @; }",
                 "function f { ls; @; }", "ls | { ls; @; }", "{ ls; @; } | cat", "{ ls; @; } &\nwait", "@ &\nwait", "true && @ &\nls", "@ && ls &\nwait",
                 "@ |\ncat", "false && { ls; @; } && ls", "{ @ && ls & wait; }",
                 "ls | @", "ls |\n@", "@ > /non/c/e", "@ < /non/c/e", "enable -n cd; @", "set -r; @", "if [[ a == b ]] {\nls; @\n}",
                 "for i () {\nls; @\n}", "{ ls; @; } < /non/c/e", "{ ls; @; } 2> /non/c/e", "{ ls; @; } <&9", "@ <&9", "@ >&9", "@ <&$Z", "@ <&\"$Z\"", "if ((0)) @", "while ((0)) @",
                 "coproc { ls; @; }", "coproc W { ls; @; }", "@ < /non/c/e && { { ls; }; @; }", "@ || f() { @\n} & wait","( ls; @ )", "x=$(ls; @)", "case a in b) if x; then ls; @; fi;; esac")

    def test_si_resta_dove_si_era(self):
        for usa in (SALVA, f"env {SALVA}", "G=git; $G commit -m x", f"if true; then {SALVA}; fi"):
            self.fermati(f"cd m; {forma.replace('@', 'cd ../l')}; {usa}" for forma in self.NON_PARTE)

    def test_un_ramo_solo_basta(self):
        self.fermati((f"cd l; if a; then cd ../m; else cd ../l/s; fi; {SALVA}", f"cd l; case x in a) cd ../m;; b) cd ../l;; esac; {SALVA}",
                      f"cd l; if a; then ls; cd ../m; else ls; cd ../l; fi; {SALVA}", f"cd m; true || {{ ls; cd ../l; }} && {SALVA}",
                      f"cd l; if a; then ls; cd ../m; elif b; then cd ../l; fi; {SALVA}"))

    def test_le_graffe_di_una_funzione(self):
        for forma in ("function g { { ls; }; @; }", "function g\n{ ls; @; }", "function g()\n{ { ls; }; @; }", "g() { { ls; }; @; }", "coproc { { ls; }; @; }",
                      "W=../l; function g { { ls; }; cd $W; }"):
            self.fermati((f"cd m; {forma.replace('@', 'cd ../l')}; env {SALVA}",))
        self.liberi((f"cd l; function g {{ {{ ls; }}; ls; }}; {SALVA}",))

    def test_un_ciclo_riparte_da_dove_e_arrivato(self):
        self.fermati((f"cd l; for i in 1 2; do {SALVA}; cd ../m; done", f"cd m/a/b; for i in 1 2; do cd ..; done; cd ../l; cd -; {SALVA}",
                      f"cd l; for i (1 2) {{\n{SALVA}; cd ../m\n}}"))
        self.liberi((f"cd l; for i in 1 2; do {SALVA}; ls; done", f"cd l; for i in 1 2; do cd s; ls; cd ..; done; {SALVA}"))

    def test_la_parentesi_di_un_caso_non_e_una_sottoshell(self):
        self.fermati((f"cd l; (cd ../m; case a in a) ls;; esac; {SALVA})", f"cd l; (cd ../m; case a in (a) ls;; b) ls;; esac; {SALVA})",
                      f"cd l; (cd ../m; case a in a) cd ./s;; esac; {SALVA})"))

    def test_un_cd_a_ogni_comando(self):
        self.fermati(f"cd l; trap 'cd ../m' {quando}; ls; {usa}" for quando in ("DEBUG", "err", "RETURN") for usa in (SALVA, f"env {SALVA}"))
        self.liberi((f"cd l; trap 'cd ..; rm -f x' EXIT; {SALVA}", f"cd l; trap 'echo ciao' DEBUG; {SALVA}"))

    def test_una_cartella_messa_da_parte(self):
        self.fermati((f"dirstack=(/x/m); popd; {SALVA}", f"cd m; pushd ../l; cd ..; popd; {SALVA}", f"cd m; cd ../l &\nwait; cd ../l; cd -; {SALVA}"))

    def test_resta_libero(self):
        self.liberi((f"cd m; cd ../l 2>&1; env {SALVA}", f"cd m; cd ../l 2>&-; env {SALVA}", f"cd m; {{ ls; cd ../l; }} > /dev/null; {SALVA}", f"cd l && {SALVA}", f"cd m; ls; cd ../l; {SALVA}", f"cd m; {{ ls; cd ../l; }}; {SALVA}", f"[ -d l ] && {{ ls; cd l; }} && {SALVA}",
                     f"cd m && {{ ls; cd ../l; }} && {SALVA}", f"if a; then cd l; else cd l/s; fi; {SALVA}",
                     f"echo if; fi; done; }}; {SALVA}", "cd m; for f in a b; do cat $f; done; git log",
                     f"case a in a) cd l;; esac; {SALVA}"))

    def test_troppi_cicli_nel_dubbio_fermi(self):
        self.fermati(("for a in b; do " * 30 + "cd x; git status; " + "done; " * 30,))

    def test_dalla_porta_vera(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(mp.comune, "git", lambda cartella, *_: "main" if os.path.realpath(cartella).startswith(os.path.realpath(t) + "/m") else "ai/x"):
            for d in ("m/s", "l/s"):
                (Path(t) / d).mkdir(parents=True)
            evento = {"tool_name": "Bash", "cwd": t, "tool_input": {"command": f"cd m; false && {{ ls; cd ../l; }}; {SALVA}"}}
            self.assertEqual((mp.da_evento(evento) or [None])[0], "blocca")
            lontano = "/".join(["l", *"abcdefghiln"])  # più in fondo di quante volte si rilegge un ciclo
            (Path(t) / lontano).mkdir(parents=True)
            for fermo in (f"cd l; if a; then ls; cd s; else ls; cd ../m; fi; {SALVA}", f"cd l; (cd ../m; case a in a) ls; cd s; {SALVA};; esac)"):
                evento["tool_input"]["command"] = fermo
                self.assertEqual((mp.da_evento(evento) or [None])[0], "blocca", fermo)
            evento["tool_input"]["command"] = f"cd {lontano}; while a; do cd ..; done; {SALVA}"
            self.assertEqual(mp.da_evento(evento), ("blocca", mp.MOTIVO_CARTELLA))
            for fermo in (f"cd m; cd ../l/manca/..; {SALVA}", f"cd m; cd manca/../../l; env {SALVA}"):
                evento["tool_input"]["command"] = fermo
                self.assertEqual((mp.da_evento(evento) or [None])[0], "blocca", fermo)
                evento["tool_input"]["command"] = f"cd m; cd ../l; cd ../l/manca/..; cd -; {SALVA}"  # `cd -` torna a prima di prima
                self.assertEqual((mp.da_evento(evento) or [None])[0], "blocca")
            for libero in (f"cd m; cd ../l; cd s; cd -; {SALVA}", f"cd m; cd ../l/s/..; {SALVA}", f"cd l; {SALVA}"):
                evento["tool_input"]["command"] = libero
                self.assertIsNone(mp.da_evento(evento), libero)

    def test_un_ciclo_che_torna_su_dalla_porta_vera(self):
        # Le cartelle qui sono solo nomi: il giudizio cambia con i livelli sopra la partenza, e quelli della cartella
        # provvisoria sono pochi su Linux e tanti sul Mac (`/var/folders/…/T/…`).
        posto = "/casa-finta/lavoro"
        ci_sono = {"/", "/casa-finta", posto, *(f"{posto}/{d}" for d in ("l", "l/s", "m", "m/s"))}
        with mock.patch.object(mp.os.path, "isdir", lambda via: os.path.normpath(via) in ci_sono), \
                mock.patch.object(mp.comune, "git", lambda cartella, *_: "main" if os.path.normpath(cartella).startswith(posto + "/m") else "ai/x"):
            def giudizio(comando):
                return mp.da_evento({"tool_name": "Bash", "cwd": posto, "tool_input": {"command": comando}})
            self.assertIsNone(giudizio(f"cd l; for i in 1 2; do cd s; ls; cd ..; done; {SALVA}"))
            self.assertEqual((giudizio(f"cd m; for i in 1 2; do cd s; ls; cd ..; done; {SALVA}") or [None])[0], "blocca")


class TestUnTestoChePartePerMezzoDiUnAltro(Base):
    """G106: un testo che un altro programma fa partire, con una variabile al posto di un pezzo del comando."""

    PROGRAMMI = ('python3 -c "import os; os.system(\'@\')"', 'python3 -c "import subprocess; subprocess.run(\'@\', shell=True)"',
                 "perl -e \"system('@')\"", "ruby -e \"system('@')\"", "node -e \"require('child_process').execSync('@')\"",
                 'awk "BEGIN{system(\\"@\\")}"', "php -r \"system('@');\"", "lua -e \"os.execute('@')\"",
                 "Rscript -e \"system('@')\"", 'vim -c "!@" -c q', 'echo "!@" | ed', 'python3 <<E\nimport os; os.system("@")\nE',
                 "python3 <<< \"import os; os.system('@')\"", "echo \"import os; os.system('@')\" | python3",
                 "echo \"import os; os.system('@')\" > f.py; python3 f.py", 'perl <<E\nsystem("@");\nE',
                 "export C; python3 -c 'import os; os.system(\"@\")'", 'at now <<< "@"', "at now <<E\n@\nE", 'batch <<< "@"',
                 'crontab <<< "@"', 'printf "a:\\n\\t@\\n" | make -f -', 'printf "a:\\n\\t@\\n" > Makefile; make')
    SCRITTE = (("C=git", f"$C {P} origin HEAD:main"), ("C=git", f"${{C:-ls}} {P} origin HEAD:main"), (f"C={P}", "git $C origin HEAD:main"),
               ("C=xgit", f"${{C#x}} {P} origin HEAD:main"), ("C=g; D=it", f"$C$D {P} origin HEAD:main"), ("C=gi", f"${{C}}t {P} origin HEAD:main"),
               ("C=gh", "$C pr merge 5"), ("C=merge", "gh pr $C 5"), ("C=$(echo git)", f"$C {P} origin HEAD:main"), ("C=main", "git branch -D $C"),
               ("read C <<< git", f"$C {P} origin HEAD:main"), ("read C <<< gi", f"${{C}}t {P} origin HEAD:main"),
               ("read C <<< 'gh pr'", "$(echo $C) merge 5"), ("printf -v C git", f"$C {P} origin HEAD:main"), ("C='git branch'", "$(echo $C) -D main"), ("C=$(which git)", f"$C {P} origin HEAD:main"),
               ("C='--visibility public'", "gh repo edit $C"))

    def test_ogni_programma(self):
        self.fermati(f"{prima}; {programma.replace('@', testo)}" for programma in self.PROGRAMMI for prima, testo in self.SCRITTE)

    def test_un_valore_che_non_si_sa(self):
        self.fermati(programma.replace("@", testo) for programma in self.PROGRAMMI
                     for testo in (f"$X {P} origin HEAD:main", "$X pr merge 5", "$X merge 5", f"$X $Y origin HEAD:main; git {P}", f'$X {P} origin main'))

    def test_un_valore_chiaro_prima_di_uno_che_non_si_sa(self):
        # il primo valore si legge e il secondo no: quello chiaro non deve nascondere l'altro
        codice = "python3 -c \"import os; os.system('@')\""
        for prima in ("C=ls; C=$(which git)", "C=ls; read C <<< git", "C=xgit; C=$(echo $C | cut -c2-)", "C=ls; C=$(cat f || echo git)",
                      "C=git; C=$(basename $C)"):
            self.fermati(f"{prima}; {codice.replace('@', testo)}" for testo in (f"$C {P} origin HEAD:main", "$C pr merge 5"))
        self.liberi((f"C=ls; C=$(which git); {codice.replace('@', '$C -la')}",))

    def test_un_linguaggio_poco_comune(self):
        self.fermati(("julia -e \"run(\\`$X pr merge 5\\`)\"",))

    def test_un_valore_di_riserva(self):
        self.fermati(("C=${1:-git}; python3 -c \"import os; os.system('$C pr merge 5')\"",))

    def test_altri_modi_di_arrivarci(self):
        self.fermati(("echo 'gh pr' | { read C; python3 -c \"import os; os.system('$C merge 5')\"; }",
                      f"C=git; deno eval \"new Deno.Command('$C {P} origin HEAD:main')\"", f"C=git; bun -e \"Bun.\\$\\`$C {P} origin HEAD:main\\`; run('x')\"",
                      f"C=git; read T <<< \"$C {P} origin HEAD:main\"; $T", f"C=git; . <(echo \"$C {P} origin HEAD:main\")",
                      f"python3 -c \"import os; os.system('$X{' ' * 40}{P} origin HEAD:main')\""))

    def test_senza_la_lettura_nuova_sono_liberi(self):
        with mock.patch.object(mp, "_giudica_i_codici", lambda *_: None):
            for programma in self.PROGRAMMI:
                self.assertIsNone(mp.decidi(f"C=git; {programma.replace('@', f'$C {P} origin HEAD:main')}", "ai/x"), programma)

    def test_il_valore_preso_dal_codice(self):
        self.fermati(f"export C=git; {codice.replace('@', f' {P} origin HEAD:main')}" for codice in (
            "python3 -c 'import os; os.system(os.environ[\"C\"] + \"@\")'", "python3 -c 'import os; os.system(os.getenv(\"C\") + \"@\")'",
            "python3 -c 'import os; os.system(f\"{os.environ[\"C\"]}@\")'", "python3 -c 'import os; os.system(os.environ.get(\"C\", \"\") + \"@\")'",
            "perl -e 'system(\"$ENV{C}@\")'", "ruby -e 'system(\"#{ENV[%q(C)]}@\")'", "php -r 'system(getenv(\"C\").\"@\");'",
            "node -e 'require(\"child_process\").execSync(process.env.C + \"@\")'", "awk 'BEGIN{system(ENVIRON[\"C\"]\"@\")}'"))
        self.fermati(("export C=main; python3 -c 'import os; os.system(\"git branch -D \" + os.environ[\"C\"])'",
                      f"export C={P}; python3 -c 'import os; os.system(\"git \" + os.environ[\"C\"] + \" origin main\")'"))

    def test_il_motivo_dice_dei_valori(self):
        motivo = mp.decidi(f"C=git; python3 -c \"import os; os.system('$C {P} origin HEAD:main')\"", "ai/x")[1]
        self.assertEqual((motivo.startswith(mp.MOTIVO_RETE_MAIN), motivo.count(mp.NOTA_VALORI)), (True, 1))
        motivo = mp.decidi("C=gh; python3 -c \"import os; os.system('$C pr merge 5')\"", "ai/x")[1]
        self.assertEqual(motivo.count(mp.NOTA_VALORI), 1)

    def test_resta_libero(self):
        self.liberi(programma.replace("@", testo) for programma in self.PROGRAMMI
                    for testo in ("echo $X", "ls $X/bin", "$X --version", "cat $X $Y", "rm -f $X a.txt"))
        self.liberi(("C=ls; python3 -c \"import os; os.system('$C -la')\"", "C=git; python3 -c \"import os; os.system('$C log -3')\"",
                     "env -C \"$X\" bash -c 'git status'",
                     "bash -c 'echo $1 $2' x $A", f"C=git; cat > a.txt <<E\n$C {P} origin main\nE", "python3 -c 'import os; print(os.environ[\"HOME\"])'; git status",
                     "read A; python3 x.py \"$A\" b \"$B\" c \"$C\" d \"$D\" e \"$E\" f \"$F\" g; git log"))

    def test_tanti_valori(self):
        tanti = "".join(f"A=a{i}; B=b{i}; D=d{i}; " for i in range(7))
        codice = "python3 -c \"import os; os.system('@')\""
        self.liberi((tanti + codice.replace("@", "ls $A $B $D"),))  # non c'è niente di git: non ci si ferma per il numero
        self.fermati((f"{tanti}C=git; " + codice.replace("@", f"ls $A $B; $C {P} origin main"),
                      f"{tanti}C=git; ls $A $B $D; " + codice.replace("@", f"$C {P} origin main")))
        # troppi modi nello stesso pezzo, e il pezzo può essere un ordine di git: nel dubbio fermo
        presi = "python3 -c 'import os; os.system(os.environ[\"A\"] + os.environ[\"B\"] + os.environ[\"D\"] + \"@\")'"
        self.liberi((tanti + presi.replace("@", "a.txt"),))
        testo = tanti + presi.replace("@", " una gita e un merge")
        self.fermati((testo,))
        with mock.patch.object(mp, "_giudica_i_codici", lambda *_: None):
            self.liberi((testo,))

    def test_un_valore_con_un_segno_che_si_apre(self):
        self.fermati((f"C='origin ai/x{{:main,}}'; python3 -c \"import os; os.system('git {P} $C')\"",
                      f"C=git; python3 -c \"import os; os.system('$C {P} origin ai/x{{:main,}}')\""))


class TestIlDiscoSaleDaUnAltraParte(unittest.TestCase):
    """G106: `x/..`, se `x` è un collegamento, per un programma non è la cartella di prima; per `cd` sì."""

    LONTANO = (f"env -C L/.. {SALVA}", f"env --chdir=L/.. {SALVA}", f"env -CL/.. {SALVA}", f"env -C L/../sub/.. {SALVA}", f"env -C L/.. sh -c '{SALVA}'",
               "cd L; git -C .. commit -m x", "cd L; git -C ../ commit -m x", "cd L && (git -C .. commit -m x)", "cd sub; cd ../L; git -C .. commit -m x",
               "cd L; sh -c 'git -C .. commit -m x'", "sh -c 'cd L; git -C .. commit -m x'", "env -C L git -C .. commit -m x", f"env -C L env -C .. {SALVA}",
               "pushd L; git -C .. commit -m x", "X=L; cd $X; git -C .. commit -m x", "cd L; git -C . -C .. commit -m x", "cd L; git -C .. merge ai/x",
               "f() { git -C .. commit -m x; }; cd L; f", "cd L; timeout 5 git -C .. commit -m x", "cd L; echo x | xargs -I{} git -C .. commit -m x",
               f"set -o physical; cd L; cd ..; {SALVA}", f"set -P; cd L; cd ..; {SALVA}", f"setopt chase_links; cd L; cd ..; {SALVA}")
    QUI = ("cd sub; git -C .. commit -m x", f"env -C sub/.. {SALVA}", f"cd L; cd ..; {SALVA}", "cd L; git -C .. status", f"cd sub; git -C .. {P} origin ai/x",
           "env -C sub git -C .. commit -m x", f"env -C ~/.. {SALVA}")

    def test_dalla_porta_vera(self):
        with tempfile.TemporaryDirectory() as t:
            for nome, ramo in (("qui", "ai/x"), ("principale", "main")):
                os.makedirs(f"{t}/{nome}/sub")
                for comando in (["init", "-q"], ["symbolic-ref", "HEAD", f"refs/heads/{ramo}"],
                                ["-c", "user.name=a", "-c", "user.email=a@a", "commit", "-q", "--allow-empty", "-m", "x"]):
                    subprocess.run(["git", "-C", f"{t}/{nome}", *comando], check=True, capture_output=True)
            os.symlink("../principale/sub", f"{t}/qui/L")
            with mock.patch.dict(os.environ, {"HOME": f"{t}/qui/sub"}):
                for comando in (*self.LONTANO, *self.QUI):
                    with self.subTest(comando=comando):
                        risposta = mp.da_evento({"tool_input": {"command": comando}, "cwd": f"{t}/qui"})
                        self.assertEqual(risposta is not None, comando in self.LONTANO)


if __name__ == "__main__":
    unittest.main()
