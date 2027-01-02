"""Ordini G91b e G96b (sessione L320): due strade vecchie per cui un testo diventa comando senza che il guardiano dei
rami principali lo veda.

G91b: la regola di G91 (un valore aperto dalla shell di FUORI dentro un testo che un esecutore rilegge) vale anche
quando il testo arriva alla shell dalla barra `|`, dal punto (`. <(…)`, come `source`) o da un blocco `<<EOF` senza
apici. G96b: un nome corto della shell (alias) non vale nella shell delle sessioni, che legge il comando tutto
insieme, ma vale dentro `eval '…'`, in `bash -c` con `expand_aliases` (o `-i`), in `source` di zsh: un alias che
nomina git o gh è sempre fermo, e un alias qualsiasi è fermo insieme a un programma che rilegge un testo. Le forme
sono quelle del giudizio del controllore della PR 1007 (punti 6, 7 e la riga M32). Si chiede solo il giudizio al
guardiano: niente si lancia.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = f"{P} origin HEAD:main"
TESTO = "git -C '$X' status"  # fra virgolette doppie la shell di fuori apre $X: chiude l'apice e aggiunge un comando


class Base(unittest.TestCase):
    def fermati(self, comandi, motivo=None, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    if motivo:
                        self.assertEqual(risposta[1], motivo, c)

    def liberi(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


class TestTestoDallaBarra(Base):
    """G91b: il testo dato a una shell con la barra `|`."""

    def test_le_forme_del_giudizio(self):
        self.fermati((f'echo "{TESTO}" | bash', f'echo "{TESTO}" | sh', f'echo "{TESTO}" | zsh',
                      f'echo "{TESTO}" | bash -s', f'echo "{TESTO}" | sh -', f"printf '%s' \"{TESTO}\" | bash"),
                     mp.MOTIVO_RILETTO_STRADA)

    def test_con_le_parole_davanti_e_altri_lettori(self):
        self.fermati((f'echo "{TESTO}" | command bash', f'echo "{TESTO}" | env bash', f'echo "{TESTO}" |& bash',
                      f'echo "{TESTO}" | python3', f'echo "{TESTO}" | nice -n 5 sh', f'echo "{TESTO}" | . /dev/stdin',
                      'echo "gh pr view $X" | bash', 'echo "git log $(cat f)" | sh',
                      'echo "git status `cat f`" | sh',
                      f'cd /tmp && echo "{TESTO}" | bash'))

    def test_il_valore_aperto_dalla_shell_di_dentro_resta_libero(self):
        self.liberi(("echo 'git -C \"$X\" status' | bash", "echo \"git status\" | bash", "echo ciao | bash",
                     "echo \"$X\" | grep git", "git log --format=%h | sh -c 'cat'",
                     "gh api \"repos/$R/pulls\" | python3 -c 'import sys; print(sys.stdin.read())'",
                     "gh pr list --json number | python3 tools/leggi.py", "git status || echo \"$X\" | cat"))


class TestTestoDalPunto(Base):
    """G91b: `.` al posto del programma legge un testo come comandi, come `source` (già fermo)."""

    def test_punto_come_source(self):
        self.fermati((f'. <(echo "{TESTO}")', f'source <(echo "{TESTO}")', f'cd /tmp; . <(echo "{TESTO}")',
                      f'if true; then . <(echo "{TESTO}"); fi', f"'.' <(echo \"{TESTO}\")"))

    def test_punto_innocuo_resta_libero(self):
        self.liberi((". .venv/bin/activate && git status", "git add .", "find . -name '*.py'",
                     ". <(echo 'git -C \"$X\" status')", "ls . && git log -1"))


class TestBloccoSenzaApici(Base):
    """G91b: in un blocco `<<EOF` senza apici la shell di fuori apre `$X` anche fra apici semplici."""

    def test_blocco_dato_a_chi_lo_esegue(self):
        self.fermati((f"bash <<EOF\n{TESTO}\nEOF", f"sh -s <<-EOF\n\t{TESTO}\n\tEOF",
                      f"cat <<EOF > x.sh && bash x.sh\n{TESTO}\nEOF",
                      f"python3 - <<EOF\nimport os\nos.system(\"{TESTO}\")\nEOF",
                      f". /dev/stdin <<EOF\n{TESTO}\nEOF"))

    def test_blocco_con_apici_o_che_va_in_un_file_resta_libero(self):
        self.liberi((f"bash <<'EOF'\n{TESTO}\nEOF", f"bash <<\"EOF\"\n{TESTO}\nEOF", f"bash <<\\EOF\n{TESTO}\nEOF",
                     "cat > nota.txt <<EOF\ngit -C '$X' status\nEOF", "sh -c 'cat > nota.txt' <<EOF\ngit log $X\nEOF",
                     "bash <<EOF\ngit -C '\\$X' status\nEOF", "bash <<< 'git status'"))


class TestNomeCorto(Base):
    """G96b: il nome corto (alias) dentro `eval` e `bash -c`."""

    def test_le_forme_del_giudizio(self):
        self.fermati((f"alias g=git; eval 'g {INVIO}'", f"alias g=git; eval g {INVIO}",
                      "alias g=gh; eval 'g pr merge 5'",
                      f"alias g='git {P}'; eval 'g origin HEAD:main'",
                      f"bash -c 'shopt -s expand_aliases\nalias g=git\ng {INVIO}'",
                      f"bash -O expand_aliases -c 'alias g=git\ng {INVIO}'",
                      "bash -O expand_aliases -c 'alias g=gh\ng pr merge 5'"))
        # sul ramo di lavoro, dove l'invio in main non lo ferma già un'altra regola, il motivo è quello del nome corto
        self.fermati((f"alias g=git; eval 'g {INVIO}'", f"alias g='git {P}'; eval 'g origin HEAD:main'"),
                     mp.MOTIVO_NOME_CORTO, rami=("ai/x",))

    def test_altre_forme(self):
        """Le forme scritte a pezzi o in un altro modo: alcune le fermava già un'altra regola (`$G`, `$'…'`)."""
        self.fermati((f"alias g='gi''t'; eval 'g {INVIO}'", f"alias g=$'\\x67it'; eval 'g {INVIO}'",
                      f"alias g=\"$G\"; eval 'g {INVIO}'", f"\\alias g=git; eval 'g {INVIO}'",
                      f"builtin alias g=git; eval 'g {INVIO}'", f"alias -g G=git; eval 'G {INVIO}'",
                      f"aliases[g]=git; eval 'g {INVIO}'", f"BASH_ALIASES[g]=git; eval 'g {INVIO}'",
                      f"A=alias; $A g=git; eval 'g {INVIO}'", f"zsh -c 'alias g=git\ng {INVIO}'",
                      f"bash -ic 'alias g=git\ng {INVIO}'", f"alias g=git; source /dev/stdin <<< 'g {INVIO}'",
                      f"eval 'alias g=git'; eval 'g {INVIO}'", f"alias g=echo; eval 'g {INVIO}'",
                      f"alias g=git; . /dev/stdin <<< 'g {INVIO}'"))

    def test_un_alias_che_nomina_git_o_gh_e_fermo_anche_da_solo(self):
        self.fermati(("alias g=git", "alias g='gh pr'", "alias s='git status'"), mp.MOTIVO_NOME_CORTO)

    def test_restano_liberi(self):
        self.liberi(("alias", "alias ll='ls -l'", "unalias g; git status", "gh alias list",
                     "git config --get-regexp alias", "git status", "alias ll='ls -l'; ls"))


class TestRigaM32(Base):
    """Riga M32 del giudizio della PR 1007: un programma che è solo testo (`$'x'`) seguito da una variabile resta
    libero, dalla parte sicura."""

    def test_resta_libero(self):
        self.liberi(("$'x' $Y",))


class TestRiparoDellaPR1015(Base):
    """Riparo dopo il giudizio del controllore sulla PR 1015: le varianti vicine A1, B1, B2, B4 e le tre righe senza
    prova (M3, M11, M17)."""

    def test_a1_alias_da_una_variabile_con_le_graffe_o_a_pezzi(self):
        self.fermati((f"A=alias; \"${{A}}\" g=git; eval 'g {INVIO}'", f"A=al; ${{A}}ias g=git; eval 'g {INVIO}'",
                      f"A=ias; al$A g=git; eval 'g {INVIO}'", f"A=al; \"${{A}}ias\" g=git; eval 'g {INVIO}'",
                      f"A=al; B=ias; $A$B g=git; eval 'g {INVIO}'", f"A=ali; ${{A}}\"as\" g=git; eval 'g {INVIO}'",
                      f"A=al; ${{A}}ias g=git\neval 'g {INVIO}'", f"A=al; ${{A}}ias -g g=git; eval 'g {INVIO}'",
                      f"A=al; ${{A}}ias g=echo; eval \"g {INVIO}\""))
        self.fermati((f"A=al; ${{A}}ias g=git; eval 'g {INVIO}'",), mp.MOTIVO_NOME_CORTO, rami=("ai/x",))

    def test_a1_un_programma_da_una_variabile_senza_nome_valore_resta_libero(self):
        self.liberi(("A=al; echo ${A}ias", "$PY -m tools.x", "\"$VENV/bin/python\" tools/x.py"))

    def test_a1_una_variabile_spezzata_in_parole_puo_essere_alias(self):
        """Punto 4 del secondo giudizio della PR 1015: la riga consigliata (contare come alias solo una parola fatta di
        pezzi di nome) libera `$A: g=git`. Ma bash spezza una variabile senza virgolette dove ci sono spazi: con
        `A="alias x"`, `$A: g=git` diventa `alias x: g=git` e crea l'alias (provato in bash con `expand_aliases`).
        Queste forme restano ferme; il falso allarme `echo "$f: a=1"; bash x.sh` resta, dalla parte sicura."""
        self.fermati((f"bash -O expand_aliases -c 'A=\"alias x\"; $A: g=git\ng {INVIO}'",
                      f"A='alias x'; $A: g=git; eval 'g {INVIO}'", f"A='alias '; $A/ g=git; eval 'g {INVIO}'",
                      f"A='alias x'; ${{A}}, g=git; eval 'g {INVIO}'"))
        self.fermati(("A='alias x'; $A: a=1; bash x.sh", "A='alias '; $A/ a=1; bash x.sh"), mp.MOTIVO_NOME_CORTO,
                     rami=("ai/x",))
        forme = ("${A}ias", "al$A", "$A$B", '"${A}"', '${A}"as"', '"${A}ias"', "${A:-alias}", "a$A", "${!A}",
                 "${A[0]}", '"$@"', "$*", "$'\\x61lias'")
        self.fermati(tuple(f"{forma} a=1; bash x.sh" for forma in forme), mp.MOTIVO_NOME_CORTO, rami=("ai/x",))
        self.fermati(tuple(f"{forma} g=git; eval 'g {INVIO}'" for forma in (*forme, "`echo alias`")))

    def test_b1_rinvio_con_la_e_commerciale_prima_della_barra(self):
        self.fermati((f'echo "{TESTO}" 2>&1 | bash', f'echo "{TESTO}" >&2 | bash', f'echo "{TESTO}" 1>&2 | bash',
                      f'echo "{TESTO}" &>/dev/stdout | bash', f'echo "{TESTO}" 2>&1 | sh',
                      f'echo "{TESTO}" &>> /dev/stdout | bash', f'echo "{TESTO}" 0<&- | bash'),
                     mp.MOTIVO_RILETTO_STRADA)

    def test_b1_una_lunga_fila_di_cifre_si_guarda_in_fretta(self):
        """Avviso S8786 di Sonar sulla PR 1015: su 40.000 cifre di fila la ricerca dei rinvii impiegava secondi, ora
        millesimi. Si misura solo quella ricerca: il giudizio intero ne fa anche altre, con i loro tempi."""
        def fila(quante):
            return f'echo {"1" * quante} | bash'

        self.assertEqual(mp._senza_rinvii_e(fila(40_000)), fila(40_000))
        controlla_il_tempo(self, mp._senza_rinvii_e, fila, (4000, 40_000))

    def test_b1_i_rinvii_tolti_uno_per_uno(self):
        """I risultati sono scritti a mano: ogni rinvio diventa uno spazio, anche due attaccati (`12<&2>&`)."""
        for testo, atteso in (("12<&2>&", "  "), ("2>&1", " "), (">&2-", " "), ("&>>f", " f"), ("a1<&-", "a "),
                              (">&12<&", "  "), ("a>&1-2<&3", "a  "), ("1&>f", "1 f"), ("٣>&1", " "),
                              ("12 >&2", "12  ")):
            with self.subTest(testo=testo):
                self.assertEqual(mp._senza_rinvii_e(testo), atteso)

    def test_b2_shell_lanciata_da_un_altro_programma_con_un_opzione(self):
        self.fermati((f'echo "{TESTO}" | nohup -- bash', f'echo "{TESTO}" | env -i sh', f'echo "{TESTO}" | env -- bash',
                      f'echo "{TESTO}" | stdbuf -o0 sh', f'echo "{TESTO}" | script -q /dev/null bash',
                      f'echo "{TESTO}" | busybox sh', f'echo "{TESTO}" | caffeinate -i bash',
                      f'echo "{TESTO}" | nice -- bash', f'echo "{TESTO}" | command -p bash',
                      f'echo "{TESTO}" | xcrun bash', f'echo "{TESTO}" | arch -arm64 bash',
                      f'echo "{TESTO}" | env -i /bin/sh -', f'echo "{TESTO}" | env -i python3'),
                     mp.MOTIVO_RILETTO_STRADA)
        self.fermati((f"nohup -- bash <<EOF\n{TESTO}\nEOF", f"busybox sh <<EOF\n{TESTO}\nEOF",
                      f"env -i bash 2>&1 <<EOF\n{TESTO}\nEOF"))

    def test_b2_un_nome_di_shell_dopo_un_filtro_resta_libero(self):
        self.liberi(('git log "$X" | grep -c bash', 'git -C "$D" log | tail -n 5 | grep sh',
                     'git log "$X" 2>&1 | head', 'gh pr view "$N" --json body | jq -r .body | less',
                     "git status 2>&1 | tail -5", "make test 2>&1 | tee log.txt", "echo ciao 2>&1 | bash",
                     "git diff | stdbuf -o0 grep x", "git log | nohup -- cat"))

    def test_b4_il_testo_passa_da_una_variabile(self):
        self.fermati((f'T="{TESTO}"; eval "$T"', f'T="{TESTO}"; bash -c "$T"', f'T="{TESTO}"; sh -c "$T"',
                      f'T="{TESTO}"; bash <<< "$T"', f'T="{TESTO}"; echo "$T" | bash',
                      f'T="{TESTO}"; printf "%s" "$T" | sh', f'T="{TESTO}"; eval $T',
                      f'export T="{TESTO}"; eval "$T"', f'T="{TESTO}"\neval "$T"', f'T="{TESTO}" && zsh -c "${{T}}"',
                      f"bash -c 'T=\"git log $X\"; eval \"$T\"'"))
        self.fermati((f'T="{TESTO}"; eval "$T"',), mp.MOTIVO_RILETTO, rami=("ai/x",))

    def test_b4_variabili_di_tutti_i_giorni_restano_libere(self):
        self.liberi(('T="git status"; eval "$T"', 'T="ls $X"; eval "$T"', 'R="$(git rev-parse HEAD)"; echo "$R"',
                     'D="$HOME/x"; git -C "$D" status', "T='git -C \"$X\" status'; eval \"$T\"",
                     'T="git log $X"; echo ciao | bash'))
        self.liberi(('MSG="fix $X"; git commit -m "$MSG"',), rami=("ai/x",))  # su main un commit è fermo comunque
        # un'altra variabile con un nome che comincia allo stesso modo non porta il testo
        self.assertFalse(mp._valore_riletto_da_variabile('T="git log $X"; echo "$TT" | bash'))

    def test_m3_expand_aliases_con_un_alias_qualsiasi(self):
        """Riga M3: senza il controllo di `expand_aliases` questo comando passerebbe."""
        self.fermati(("alias g=ls\nshopt -s expand_aliases\ng",), mp.MOTIVO_NOME_CORTO)

    def test_m11_blocco_con_apici_dato_alla_shell_guardato_per_gli_alias(self):
        """Riga M11: un blocco `<<'EOF'` dato a zsh è letto come comandi: l'alias dentro conta."""
        self.fermati((f"zsh <<'EOF'\nalias g=git\ng {INVIO}\nEOF",
                      f"nohup -- zsh <<'EOF'\nalias g=git\ng {INVIO}\nEOF", f"env -i zsh 2>&1 <<'EOF'\nalias g=git\ng {INVIO}\nEOF"),
                     mp.MOTIVO_NOME_CORTO)

    def test_m17_la_barra_dentro_un_testo_riletto(self):
        """Riga M17: la barra dentro un testo che `bash -c` rilegge."""
        self.fermati(("bash -c 'echo \"git log $X\" | sh'",), mp.MOTIVO_RILETTO_STRADA)


# ---------------------------------------------------------------------------------------------------------------
# Ordine G80d (sessione L362): il guardiano divide il comando come fanno le shell anche dentro i conti, dopo un cambio di
# cartella e nei testi incorporati dentro `$(…)`. Ogni forma è stata lanciata con programmi finti in bash 3.2, 5.2 e 5.3,
# zsh, ksh e dash: parte in almeno una. Qui si chiede solo il giudizio.
# ---------------------------------------------------------------------------------------------------------------
UNIONE = "gh pr " + "merge 5"
SALVA = "git " + "commit -m x"
IN_MAIN = {"ai/x": (f"git {INVIO}", UNIONE, "gh pr mer$()ge 5"), "main": (SALVA, f"nice -n 5 {SALVA}", f"stdbuf -oL {SALVA}",
                                                                      "G=git; false && G=echo; $G " + "commit -m x")}


def ramo_di(cartella):
    """Il ramo di una cartella finta: `principale` è su main, le altre su un ramo di lavoro."""
    return "main" if "principale" in cartella else "ai/x"


class ComeLaShell(Base):
    def fermi_ovunque(self, forme):
        """Ogni forma ha una `@` al posto del comando: è ferma con tutti quelli che entrano in un ramo principale."""
        for ramo, comandi in IN_MAIN.items():
            self.fermati([forma.replace("@", comando) for forma in forme for comando in comandi], rami=(ramo,))

    def fermi_dopo_un_cd(self, forme):
        for forma in forme:
            for salva in IN_MAIN["main"]:
                comando = forma.replace("@", salva)
                with self.subTest(comando=comando):
                    self.assertIsNotNone(mp.decidi(comando, "ai/x", ramo_di))


class TestNeiConti(ComeLaShell):
    """Dentro un conto un `#` non comincia un commento e un apostrofo non comincia un testo."""

    CONTI = ("echo $((%s))", "echo $[%s]", "((%s))", 'echo "$((%s))"', "X=$((%s))", "for ((i=0;i<1;i++%s)); do :; done", "a[%s]=1",
             "echo ${X:%s}", "echo $(( (2) + %s))")
    DENTRO = ("1 # $(@)\n", "1 #$(@)\n", "1 +\n # $(@)\n 1", "1 # `@`\n", "1 # $(@)", "2#1 # $(@)")

    def test_un_cancelletto_non_nasconde_niente(self):
        self.fermi_ovunque([conto % dentro for conto in self.CONTI for dentro in self.DENTRO])

    def test_anche_in_un_testo_incorporato(self):
        self.fermi_ovunque([f"cat <<E\n{conto % '1 # $(@)'}\nE" for conto in ("$((%s))", "$[%s]")])

    def test_un_conto_con_un_testo_incorporato_dentro(self):
        self.fermi_ovunque(("echo $((1 + $(cat <<'E'\n1 # $(@)\nE\n) # $(@)\n))", "((x = $(cat <<E\n$(@)\nE\n)))",
                            "echo $((1 + `cat <<E\n\\`@\\`\nE\n`))", "echo $((1 + $((2)) + $(cat <<E\n\\$(1) $(@)\nE\n)))"))

    def test_un_cancelletto_davanti_a_un_testo_incorporato(self):
        testo = "$(cat <<'E'\n@\nE\n)"  # per alcune shell il `#` nasconde l'annuncio, e il testo diventa un comando
        self.fermi_ovunque([forma % testo for forma in ("echo $((1 # %s))", 'echo "$((1 # %s))"', "echo $((1 +\n # %s))", "echo $((1 # b # %s))",
                                                        "echo $((1 # b\n # %s))", "echo $((1\n#%s\n+1))", "echo ' # ' $((1 # %s))", "echo $[1 # %s]", "a[1 # %s]=1",
                                                        "cat <<A\n$((1 # %s))\nA", "x=`echo $[1 # %s]`")])
        self.fermi_ovunque([conto % (davanti, "$(cat <<'E'\n$(@ ) )\nE\n)") for conto in ("echo $((%s#%s\n1))", 'echo "$((%s#%s\n1))"')
                            for davanti in ("", "(1)", "1;", "1 |", "1&")])
        self.fermi_ovunque([f"echo $[1{segno}#{testo}\n1]" for segno in ";|&"])

    def test_forme_piu_annidate(self):
        self.fermi_ovunque(("((1 # l'a `echo \":) \\$(@)\"`))", "echo $[1 # l'a \"$(echo \"$((@) )\")\"\n]", "echo $((((1) # `@`\n+1)) )", "echo $(((1\n#$(@)\n)) )",
                            "echo $((1 # $(echo $(@))\n))", "echo $(echo $((1 # l'a $(case x in x) @\n;; esac)\n+1))\n)"))

    def test_fra_apici_rovesci(self):
        self.fermi_ovunque(("echo `echo \\$((1 # \\$(@)\n))`", "echo `x=\\$[1 # \\$(@)\n]`", "cat <<E\n`a[1 #\\`@\\`]=1`\nE",
                            "cat <(cat <<E\n`x=\\$[1 # \\`@\\`]`\nE\n)"))

    def test_un_apostrofo_nel_conto(self):
        self.fermi_ovunque(("((1 # l'a\n)); @",))

    def test_in_un_elenco_o_in_un_indice(self):
        self.fermi_ovunque(("a=([1 # $(@)\n]=1)", "a=(b [1 # l'a $(@)\n]=1)", "echo ${a['$(@)']}", "echo ${a[1+'`@`']}", "echo ${a[1]['$(@)']}",
                            "printf -v a['$(@)'] x", "echo ${a[0]:'$(@)'}", "echo ${?:'$(@)'}", "echo ${#PWD:'$(@)'}"))
        self.liberi(("[ -n \"$(ls 'a')\" ] && git status", "ls *['a'b].py '#'", "echo ${a['x']} $(date)", "[ 'a' = $(date) ]"), rami=("ai/x",))
        for testo in ("if [ -n \"$(ls 'a')\" ]; then ls; fi", "ls x['a'b].py"):  # una prova e un modello non sono conti
            self.assertEqual(mp._conti(testo), {})

    def test_un_caso_fra_parentesi(self):
        self.fermi_ovunque([f"echo $((1 # $( ({caso}) )\n+1))" for caso in (" case x in x) @\n;; esac\n", "case x in a|x) @;; esac")])

    def test_quello_che_non_e_un_conto_si_legge_come_prima(self):
        self.liberi(("((ls) | sort) # nota", "echo $((ls); (pwd)) # nota", "ls # $((1", "echo a[b # c", "echo ${X:-#}"))

    def test_i_conti_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(("((i <<= 1)); git status", "((x # 3)) && git status", "m['x y']=3; git status", "declare -A m; m['a']=1; ls",
                     "x=$((1 << 4)); git push -u origin ai/x", "echo $((16#ff)); git log", "echo \"$((0x1 << 2)) l'ora\"; git status",
                     "for ((i = 1 << 2; i < 9; i++)); do echo $i; done", "echo ${#X} ${X:1:2} # $((1", "echo $[1 << 2]; git status"),
                    rami=("ai/x",))


class TestDopoUnCambioDiCartella(ComeLaShell):
    """`cd` in una cartella che sta su main: vale anche per i comandi dentro `$(…)` e dentro i testi incorporati."""

    CD = ("cd principale; %s", "cd principale && %s", "cd principale\n%s", "(cd principale; %s)", "D=principale; cd $D; %s",
          "if cd principale; then %s\nfi", "cd lato; cd ../principale; %s")
    DENTRO = ("echo $(@)", 'echo "$(@)"', "echo `@`", "cat <(@)", 'X="$(@)"', "cat <<E\n$(@)\nE", "cat <<E\n`@`\nE",
              "cat <<E\n$((1 + $(@)))\nE", 'X="$(cat <<E\n$(@)\nE\n)"', "cat <<E\n$(cat <<F\n$(@)\nF\n)\nE")

    def test_i_comandi_dentro_vedono_la_cartella_nuova(self):
        self.fermi_dopo_un_cd([cd % dentro for cd in self.CD for dentro in self.DENTRO])

    def test_anche_se_il_testo_finisce_prima(self):
        self.fermi_dopo_un_cd(("cd principale; x=\"$(cat <<'E'\nE$(@)\nE\n)\"", "cd principale; x=\"$(cat <<'E'\n:) $(@)\nE\n)\""))

    def test_un_testo_fra_apici_rovesci_in_un_altro_testo(self):
        dentro = "`cat <<'Q'\nl'a )\nQ\n@\necho l\\\\'a`"
        self.fermi_dopo_un_cd([f"cd principale; cat <<E\n{dentro}\nE", f"(cd principale; cat <<E\nl'a << b:) {dentro}\"x\"\nE\n)"])

    def test_un_cd_dentro_non_sposta_gli_altri(self):
        self.fermi_dopo_un_cd(("cd principale; echo $(cd ..) $(@)", "cd principale; X=$(@); cd ..", "cd principale; cat <<E\n`cd ..`$(@)\nE",
                               "cd principale; x=$(cat <<EOF\n$(case x in x) @\n;; esac\n)a) b;;\nEOF\n)"))

    def test_dentro_la_cartella_di_git(self):
        self.fermati(("cd .git && echo $(echo x > config)", "cd .git\ncat <<E\n$(echo x > hooks/pre-push)\nE"), rami=("ai/x",))

    def test_un_cd_che_resta_dentro_non_conta_fuori(self):
        for comando in (f"cd lato; echo $({SALVA})", f"cd lato && cat <<E\n$({SALVA})\nE", f"cd principale; ls; cd ../lato; {SALVA}",
                        "cd principale; echo $(git status) $(git log)", "cd principale; cat <<E\n$(date)\nE"):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))


class TestDoveFinisceUnTesto(ComeLaShell):
    """Un testo incorporato dentro `$(…)`: ogni shell ha la sua idea di dove finisce. Vale la più severa."""

    APRE = ("x=\"$(cat <<%s\n{}\nEOF\n)\"", "x=$(cat <<%s\n{}\nEOF\n)", "git status -m \"$(cat <<%s\n{}\nEOF\n)\"", "cat <(cat <<%s\n{}\nEOF\n)",
            "x=\"$(echo \"$(cat <<%s\n{}\nEOF\n)\")\"")
    FINE = ("'EOF'", "EOF", '"EOF"')
    # G80d punto 9: la riga che comincia con la parola di fine
    RIGHE = ("nota\nEOF$(@)", "nota\nEOF)$(@)", "EOF) $(@)", "EOF#)\n$(@)", "EOF $(@)")
    # G80d punto 8: una parentesi nel testo, che per il bash 3.2 chiude
    SEGNI = (":) $(@)", "1) $(@)", ") `@`", "a)\n$(@)", "l'a l'b) $(@)", "(a)) $(@)", "\"a\") $(@)")

    def forme(self, righe):
        return [(apre % fine).format(riga) for apre in self.APRE for fine in self.FINE for riga in righe]

    def test_alla_riga_che_comincia_con_la_parola_di_fine(self):
        self.fermi_ovunque(self.forme(self.RIGHE))
        self.fermi_ovunque(("x=\"$(cat <<'E'\nE)\"; @\nE\n)\"", "x=$(cat <<'E'\nE)\n@\nE\n)", "x=\"$(cat <<-'E'\n\tE$(@)\n\tE\n)\""))

    def test_solo_alla_riga_uguale_alla_parola_di_fine(self):
        self.fermi_ovunque([f"x=\"$(cat <<{fine}\n{riga}\nEOF\n{dopo}\n)\"" for fine in self.FINE for riga in ("EOF)", "l'a\nEOF)\n<<<x E")
                            for dopo in ("(@)", "{ @\n}", "echo l\\'a; @")])

    def test_un_testo_dentro_un_altro(self):
        self.fermi_ovunque(("cat <(cat <<A\nA$(true && x=$(cat <<'E'\nE$(@)\nE\n))\nA\n)", "cat <(cat <<-A\nl'a\n\n$(cat <(cat <<\"E\"\nE$(@)\nE\n) )\nA\n)"))

    def test_due_testi_nello_stesso_comando(self):
        self.fermi_ovunque([f"X=$(cat <<{a} <<{b}\n{netta}\n){dopo}\n{b.strip(chr(39))}\n)" for a, netta in (("'E#'", "E#"), ("E'O'F", "EOF"), ("'A'", "A"))
                            for b in ("B", "'B)'") for dopo in ("\n@", " @", "$(@)")])
        # il bash nuovo finisce il primo a metà di una riga, e cerca il secondo dalla riga dopo
        self.fermi_ovunque([f"{prima}X=$(cat <<'E' <<{b}\nl'a\nE) @\nE\nè)\n{b}{dopo}" for prima in ("", "cat <<Q\nl'a\nQ\n") for b in "EF"
                            for dopo in ("\n'", "\n)", "\n# l'a")])
        self.fermi_ovunque(("X=${X:-$(X=$(<<'E' <<'E' \nl'a\n\nE) @) \nE\nè)\nE\n} \n#'", "X=$(cat <<'B)' <<A\nx\nB)\n@\nA\n)",
                            "X=$(cat <<'E' <<'F' \nE x) echo\nl'b\nF\n@\n# l'a"))

    def test_un_testo_dentro_un_caso_dentro_un_testo(self):
        due_modi = mp._senza_testi_dentro("$(case x in x) cat <<'Q'\nl'a\nQ\nesac)")
        self.assertEqual(list(due_modi), ["$(case x in x) cat <<'Q'\nl'a\nQ\nesac)", "$(case x in x) cat <<.tolto.\nesac)"])
        self.fermi_ovunque(("cat <<E\n$(case x in *) cat <<'Q'\nl'a\nQ\n@\nesac)\nE", "cat <<E\n$(case x in x) cat <<'Q' <<'R'\nl'a\nQ\n)\nR\n@\nesac)\nE"))

    def test_il_dollaro_con_l_apice_dopo_un_testo(self):
        self.fermi_ovunque(("cat <<Q\nl'a\nQ\nX=$(cat <<'E'\n) $'l\\'a'; @\n\nE\n)", "cat <<Q\nl'a\nQ\nX=$(cat <<'E'\nE x)\n$'l\\'a'; @\n\nE\n)"))

    def test_a_una_parentesi_del_testo(self):
        self.fermi_ovunque(self.forme(self.SEGNI))
        self.fermi_ovunque(("x=$(cat <<'E'\n:); @\nE\n)", "x=\"$(cat <<E\n# ) $(@)\nE\n)\"", "x=\"$(cat <<E\nl'a) $(@)\n\nE\n)\""))

    def test_a_una_parentesi_in_posti_strani(self):
        self.fermi_ovunque(("cat <(cat <<'E'\n# ) $(@)\nE\n)", "echo \"$(cat <<'E'\n # l'a\n:) $(@)\\'\nE\n)\"", "X=`x=\"$(true; cat <<'E'\n:) $(@)\n\nE\ntrue)\"`",
                            "echo $(echo \"$(x=$(cat <<'E'\n\n) $(@)\nE\n))\" )", "echo $(x=$(cat <<'E'\n:)\n$(@)\n(\nE\n))",
                            "x=$(cat <<-'E'\n\t:) $(@)\n\tE\n)",
                            "x=\"$(true; cat <<'E'\n:) $(@)\nE\n)\"", "x=\"${Y:-$(cat <<'E'\n:) $(@)\nE\n)}\"", "echo $[$(cat <<'E'\n:) $(@)\nE\n)]",
                            "cat <<A\n$(cat <<'E'\n:) $(@)\nE\n)\nA", "cat <<'A' # nota\nl'a\nA\nx=\"$(cat <<'E' # b\n:) $(@)\nE\n)\"",
                            "x=\"$(cat <<<a; cat <<'E'\n:) $(@)\nE\n)\"", "x=\"$(cat <<'E'\n(\nE\n:) $(@)\nE\n)\"; ls"))

    def test_dopo_un_apostrofo_che_finisce_piu_avanti(self):
        """Un apostrofo dentro `$(…)`, in un testo o in un commento, per il bash del Mac si chiude al prossimo: conta quello dopo."""
        dentro = ("cat <<'Q'\nl'a\nQ\n", "cat <<Q\nl'a\nQ\n", "ls # l'a\n")
        self.fermi_dopo_un_cd([f"cd principale; {forma % testo}{dopo}" for forma in ('X="$(%s)"', 'echo "$(%s)"') for testo in dentro
                               for dopo in ("\necho 'b)\"\n(`@`)", "')\"\n(\n`@`)\n", "\necho 'b)\" $(@)")])
        self.fermi_dopo_un_cd(["cd principale; echo `X=\"$(ls # l'a\n)\"\necho 'b)\"\n(\\`@\\`)`"])

    def test_un_testo_annunciato_alla_fine_dei_comandi_dentro(self):
        """`$(cat <<EOF)`: per una shell il testo viene alla riga dopo, per un'altra non c'è."""
        self.fermi_ovunque(("X=$(cat <<EOF)\nl'a\nEOF\n@", "X=$(cat <<EOF)\n$(@)\nEOF"))

    def test_un_cancelletto_a_inizio_riga_in_un_conto(self):
        self.assertEqual(mp._con_il_commento("echo $((1\n# $(cat <<E\n+1))"), "echo $((1\n\n+1))")

    def test_i_commenti_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(("X=$(ls # l'elenco\n)\necho \"c'è\"; git status", "X=$(ls) # l'elenco\ngit log # c'è (forse)", "cd principale; echo \"$(ls # tutto\n)\"; git status"))

    def test_un_apostrofo_col_dollaro_fra_virgolette(self):
        self.fermi_ovunque(("x=\"$(echo $'a\\'b'\n@\n)\"", "x=\"$(\n($'a\\'b')\n@\n)\""))
        stato = mp._stato_nuovo("", "ai/x", ramo_di)  # la lettura in più non sposta la cartella un'altra volta
        self.assertIsNone(mp._primo_fermo(["cd a; echo $'b'"], stato, 0))
        self.assertEqual(stato["dove"]["qui"], "a")

    def test_apici_rovesci_uno_dentro_l_altro(self):
        self.fermi_ovunque(('echo "`echo \\`@\\``"', "echo `echo \\`@\\``", 'echo "$(echo `echo \\`@\\``)"', 'echo "l\'a `echo \\`@\\``"',
                            'echo "`echo \\`echo \\\\\\`@\\\\\\`\\``"', 'echo "${X:-`echo \\`@\\``}"', 'echo "$((1+`echo \\`@\\``0))"'))

    def test_un_apice_rovescio_che_non_si_chiude(self):
        self.fermi_ovunque(("cat <<E\n`echo \nE\n\\$(@)`", "cat <<E\n`\n@\nE", "echo $(cat <<E\nE)\n`cat <<Q\nl'a\nQ\n@`\nE\n)", "x=\"$(cat <<E\na `b` ` c\n@\nE\n)\"",
                            "x=$(cat <<E\nE `x=\"\\$(true; cat <<- E\n\\\\'\\$(@)\nE\ntrue)\"`\nE\n)"))

    def test_le_note_lunghe_di_tutti_i_giorni_restano_libere(self):
        note = ("Per: x\n\n1) primo\n2) secondo (con l'aggiunta)\n:)", "l'uso di `git status` (vedi docs/a.md)", "- a) uno\n- b) due; poi `ls`",
                "EOF non chiude: è una parola", "prova (1 << 2) # l'ha detto", "it's $HOME \"fatto\"")
        self.liberi([f"{comando} \"$(cat <<{fine}\n{nota}\nEOF\n)\"" for nota in note for fine in ("'EOF'", '"EOF"')
                     for comando in ("git commit -m", "gh pr create --draft --title x --body", "echo")], rami=("ai/x",))
        self.liberi([f"cat > nota.md <<'EOF'\n{nota}\nEOF\ngit status" for nota in note])


class TestTestiLunghissimi(ComeLaShell):
    """Un testo finto lunghissimo non deve far perdere tempo: oltre un certo numero di pezzi ci si ferma e lo si dice."""

    def test_i_tetti(self):
        self.fermati(("\\$(" * 4000, "$'a' " * 2400, "cd x; echo " + "`x` " * 3000, "x=$(cat <<'E'\n" + "E)\n" * 4000, "$((1 # " * 3000,
                      "cd a; " * mp._TETTO_PEZZI), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.assertIsNone(mp._nomi_possibili(["$A"] * 1001))
        self.assertTrue(mp._spezzata_nelle_parole(["$A"] * 1001))
        self.assertEqual(mp._nomi_possibili(["git", "status"]), [(0, ("git",))])

    def test_troppi_testi_uno_dentro_l_altro(self):
        quanti = mp._PROFONDITA + 3
        testo = "x=" + "$(cat <<E\n" * quanti + "a" + "\nE\n)" * quanti
        self.fermati((testo,), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.assertIsNone(mp._dove_finisce_prima(testo))
        self.assertIsNone(mp._dove_finisce_prima("cat <<E\n`" + "a" * mp._LUNGHEZZA + "`\nE"))  # già fermo: non si rilegge

    def test_troppe_righe_di_fine_dubbie(self):
        for testo in ("$(cat <<E\nE)\n" * 250, "$(cat <<E\nE x)\nE\n)\n" * 250):
            self.assertIsNone(mp._dove_finisce_prima(testo))
            self.fermati((testo,), mp.MOTIVO_CHIARO, rami=("ai/x",))

    def test_troppi_conti_uno_dentro_l_altro(self):
        testo = "((1 + " * 2000 + "#" + "))" * 2000
        self.assertIsNone(mp._conti(testo))
        self.fermati((testo,), mp.MOTIVO_CHIARO, rami=("ai/x",))
        self.fermi_ovunque(("a[" * 3000 + "#]=1; echo $((1 # $(@)\n))",))
        self.assertEqual(mp._conti("$((1 # " * 3000), {})  # nessuno si chiude: non c'è niente da cercare

    def test_un_valore_che_si_raddoppia(self):
        with self.assertRaises(mp._TroppoLungo):
            mp._risolvi("$X", {"X": "$X" * 70}, [])
        self.fermati(("cat <<E\n" + "X=$X$X; {\\`" * 3 + "\n)\"",), mp.MOTIVO_CHIARO, rami=("ai/x",))

    def test_contano_anche_le_parole(self):
        mp._GIUDICATI[0] = 0
        self.assertFalse(mp._troppi_pezzi([{"parole": ["a"] * mp._TETTO_PEZZI}]))
        self.assertTrue(mp._troppi_pezzi([{"parole": ["a"] * mp._TETTO_PEZZI * 3}]))

    def test_non_si_rilegge_senza_motivo(self):
        for comando in ("cat <<E\nciao\nE", "x=\"$(cat <<'E'\nuna nota (vera)\nE\n)\""):
            self.assertEqual(mp._dove_finisce_prima(comando), [])
        pezzi = []
        for ramo in ("ai/x", "main"):
            self.assertIsNone(mp.decidi("echo $(echo $(echo $(date)))", ramo))
            pezzi.append(mp._GIUDICATI[0])
        self.assertEqual(*pezzi)

    def test_sotto_i_tetti_si_giudica(self):
        self.liberi(("echo $(date); " * 60, "x=\"$(cat <<'E'\n" + "1) l'a (b)\n" * 200 + "E\n)\""), rami=("ai/x",))
        self.assertLess(mp._GIUDICATI[0], mp._TETTO_PEZZI // 10)  # il conto riparte a ogni comando

    def test_i_tempi(self):
        for nome, testo in (("conti", lambda n: "cat <<E\n" + "$((1 # 2\n)) " * n + "\nE"), ("conti aperti", lambda n: "$((1 #" * n),
                            ("righe di fine", lambda n: "x=$(cat <<'E'\n" + "Ex)\n" * n + "E\n)"), ("faccine", lambda n: "x=$(cat <<'E'\n" + ":)" * n),
                            ("comandi", lambda n: f"x=$(cat <<'E'\n" + "git status -m \"$(cat <<'E'\nciao :)\nE\n)\"\n" * (n // 4)),
                            ("nomi", lambda n: "$'a' " * n)):
            with self.subTest(testo=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (100, 1000), self.dimentica)

    @staticmethod
    def dimentica():
        for ricordi in (mp._blocchi_della_shell, mp._conti, mp._dove_finisce_prima, mp._lettore_dei_valori):
            ricordi.cache_clear()


# ---------------------------------------------------------------------------------------------------------------
# Ordine G80f (sessione L475). La parte dentro i segni `${…}`, le cartelle lette come le legge la shell, quello che la
# shell tiene da parte e lancia più tardi. Come sopra: ogni forma parte davvero in almeno una shell, qui niente si lancia.
# ---------------------------------------------------------------------------------------------------------------
class TestNeiValori(ComeLaShell):
    """Dentro `${X:-…}` i segni `<(` e `<<` possono essere solo testo: quello che c'è dopo si guarda lo stesso."""

    TESTO = "<(cat <<'E'\n%s\nE\n)"
    VALORI = ('echo "${X:-"%s"}"', 'echo "${X:-${Y:-%s}}"', 'echo "$(echo "${X:-%s}")"', 'echo "${X:-%s}"', "cat <<Q\n${X:-%s}\nQ",
              "echo \"$(cat <<Q\n${X:-%s}\nQ\n)\"")
    DENTRO = ("$(@)", "l'a $(@)", '\\"$(@)', "$(case x in x) @;; esac)", "$(case x in (x) @;; esac)", "`@`")

    def forme(self):
        return [valore % (self.TESTO % dentro) for valore in self.VALORI for dentro in self.DENTRO]

    def test_un_testo_che_non_comincia(self):
        self.fermi_ovunque(self.forme())

    def test_anche_dopo_un_cambio_di_cartella(self):
        for prima in ("cd principale; ", "f(){ cd principale; }; f; ", "cd principale\n"):
            self.fermi_dopo_un_cd([prima + forma for forma in self.forme()])

    def test_altri_segni_nei_valori(self):
        self.fermi_ovunque(("echo ${X:-<(ls # $(@)\n)}", 'echo "${X:-<(ls # `@`\n)}"', "echo ${X:-<(ls '$(@)')}", 'echo "${X:-"l\'a $(@)"}"',
                            'echo "${X:-=(cat <<\'E\'\n$(@)\nE\n)}"', 'echo "${X:-<(cat <<E\nx\nE\n)}"; @',
                            'echo "${X:-$(cat <<\'E\'\n}\nE\n)}"; @', "cat <<Q\n${X-<(ls '$( ( @\n) )')}\nQ",
                            "cat <<Q\n${X:-a>(ls '$(@)')b}\nQ", "echo \"${X:-$(echo <(cat <<'E'\n}\"\n@\n\nE\n))}\"",
                            "echo \"${X:-$(echo \"${Y:-<(cat <<'E'\n$(@)\nE\n)}\")}\""))

    def test_una_graffa_nel_testo_chiude_il_valore(self):
        """Così lo legge il bash vecchio del Mac: le righe dopo la graffa sono comandi."""
        testi = ("=(cat <<'E'\n}\"\n@\nE\n)", "cat <<E\n}\"\n@\nE\n", "cat <<\\E\n}\"\n@\n\"\nE\n", "# l\n}\"\n@\n", "echo <<<'E'\n}\"\n@\n")
        self.fermi_ovunque([forma % testo for forma in ('X="${X:-$(%s)}"', 'echo "${X:-$(echo $(%s))}"', 'echo "a ${X#$(%s)} b"') for testo in testi])
        self.liberi(("echo ${X:-$(ls\n)}; git status",))
        self.fermati(("echo ${X:-$(ls\n)}; " * (mp._VALORI_CHIUSI_PRIMA + 1),), mp.MOTIVO_CHIARO)

    def test_un_testo_dato_a_una_shell_con_la_barra_davanti_al_dollaro(self):
        for esegue in ('eval "%s"', 'bash -c "%s"', 'trap "%s" EXIT'):
            forme = [esegue % scritto for scritto in ('echo \\"\\$(@)\\"', 'echo \\"\\`@\\`\\"', "cat <<E\n\\$(@)\nE",
                                                    "echo \\\"\\${X:-<(cat <<'E'\n\\$(@)\nE\n)}\\\"")]
            self.fermi_ovunque(forme)
            self.fermi_dopo_un_cd([f"cd principale; {forma}" for forma in forme])

    def test_i_valori_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(('echo "${X:-niente}"', 'echo "${X:-"l\'altro (uno)"}"', "echo ${X:-<(ls)}", 'diff <(sort "${A:-a}") <(sort "${B:-b}")',
                     "cat <<Q\n${X:-<(cat <<'E'\nuna nota (vera)\nE\n)}\nQ", "V=\"${V:-$(git status)}\"; echo \"$V\""))


class TestContiCheNonSonoConti(ComeLaShell):
    """`$((` che la shell non chiude come un conto è un comando fra parentesi: il resto del testo si legge così."""

    CONTI = ("echo \"$(( ls ')' )\n)\"", "echo \"$(( echo '(' ) )\"", 'echo "$(( echo \\( ) )"', 'echo "$(( ls # (a\n)\n)"', "X=\"$(( echo '(' ) )\"",
             'echo "$(( case x in x) ls;; esac ) )"', 'echo "$(( ls "(" ) )"', "cat <<E\n$(( ls # (a\n)\n)\nE", 'echo "$(( ls # (a\n) | cat)"',
             'echo "$(( ls # (a\n); ls)" "$(( ls # (a\n); ls)"', 'echo "`ls # (a\n`"')

    def test_quello_che_viene_dopo_si_guarda(self):
        self.fermi_ovunque([f"{conto}\n@" for conto in self.CONTI])
        self.fermi_dopo_un_cd([f"cd principale; {conto}\n@" for conto in self.CONTI])

    def test_un_conto_dentro_un_altro(self):
        self.fermi_ovunque(('echo "$((1 # $((1 # " "$(@\n)"))\n))"', 'echo "$((1 # $(case x in *) echo $((1 # " "$(@\n)"))\nesac)\n))"',
                            'echo "$((1 # $(case x in (a) ls;; *) echo $((1 # " "$(@\n)"))\nesac)\n))"'))

    def test_un_comando_che_non_torna_non_ne_nasconde_un_altro(self):
        self.fermi_ovunque(('X="$(# l\'a)\nls\n)"\necho \'b)" echo "${X-=(cat <<-\'E\'\n$(@\n#x\n))\nE\n)}"\necho "${X:-<(ls)}"',))

    def test_troppi_conti_finti(self):
        self.fermati(('echo "$(( ls # (a\n)\n)"; ' * (mp._CONTI_FINTI + 2),), mp.MOTIVO_CHIARO, rami=("ai/x",))

    def test_restano_liberi(self):
        self.liberi((f"{self.CONTI[3]}\ngit status", 'echo "$(( 3 * (1 + 2) ))"; git log -1', "( (cd docs; ls) )"))

    def test_un_apostrofo_in_un_commento_dentro_e_fuori_dalle_virgolette(self):
        # il bash del Mac salta i commenti solo fuori dalle virgolette
        self.fermi_ovunque(("X=$(ls # l'a\n); echo \"$(ls # l'a\n)\" ')\"\n@", "X=$(#'\n) \" $(true\"$(#'\n)\")\"')\")$(@)\""))


class TestDoveSiArriva(ComeLaShell):
    """La cartella dove porta un `cd` si trova come la trova la shell, un passo dopo l'altro."""

    CARTELLE = ("cd principale; cd sotto", "cd principale/sotto; cd ..", "cd lato; cd ..; cd principale; cd sotto", "cd principale; cd /; cd -",
                "pushd principale; pushd /; popd", 'cd "$PWD/principale"', "cd $(pwd)/principale", "D=$PWD; cd $D/principale", "cd `pwd`/principale",
                "cd {principale,}", "CDPATH=principale; cd sotto", "CDPATH=principale; command cd sotto", 'cd "$X"principale', "cd ${X:-principale}",
                "read d <<<principale; cd $d", "cd $(echo principale)", "cd $(ls -d princ*)", 'cd "$OLDPWD"; cd principale; cd /; cd "$OLDPWD"',
                "cd principale | cat; cd principale; cd sotto", "cd $(dirname principale/x)", "cd lato/..; cd ./principale/.; cd ./sotto/..",
                'cd lato; cd "$OLDPWD/principale"', "cd lato; cd ~-/principale", 'cd principale; cd ..; cd "$OLDPWD"', "cd ~+/../principale",
                'cd lato; cd "$(cd ../principale && pwd)"', 'cd lato; cd "$(dirname "$PWD")/principale"', "W=$(pwd); cd lato; cd $W/principale",
                "if true; then cd principale; fi && (command cd sotto; ls)\nbuiltin cd -- lato", "cd principale; command cd /tmp")

    def test_i_passi_uno_dopo_l_altro(self):
        self.fermi_dopo_un_cd([f"{cartella}; @" for cartella in self.CARTELLE] + [f"{cartella} && @" for cartella in self.CARTELLE])

    def test_dentro_un_altro_comando(self):
        self.fermi_dopo_un_cd(("cd lato; echo $(cd ../principale; @)", "cd lato; (cd ../principale; @)", "cd lato && { cd ../principale && @; }",
                               "(cd principale; cd sotto; @)", "while read d; do cd $d; @; done <<E\nprincipale\nE",
                               "cd ${X}principale\ncat <<E\n$(command cd -P /; @)\nE", "cd $X; git -C b commit -m x",
                               "strana cd principale; cd sotto; @", "strana cd principale/sotto; cd ..; @", "pushd principale; pushd /; pushd +1; @"))

    def test_quello_che_parte_piu_tardi(self):
        corpi = ("f(){ @; }", "f() { @\n}", "function f { @; }", "f() ( @ )", "f(){ if true; then @; fi; }", "f() if true; then @; fi",
                 "f() for i in 1; do @; done", "f(){ { @; }; }", "eval 'f(){ @; }'", "eval 'f(){ echo $(@); }'", "f(){ echo $(@); }")
        self.fermi_dopo_un_cd([f"{corpo}; cd principale; f" for corpo in corpi] + [f"{corpo}; g(){{ cd principale; }}; g; f" for corpo in corpi])
        self.fermi_dopo_un_cd(("trap '@' EXIT; cd principale", "trap '@' 0; cd principale", "trap -- '@' EXIT; cd principale", "f(){ @; }; trap f EXIT; cd principale",
                               "cd principale; trap '@' EXIT", "trap 'cd ../principale; @' EXIT; cd lato", "trap 'cd principale/; @' 0", "f(){ trap '@' EXIT; cd principale; }; f",
                               "f(){ cd ../principale; @; }; cd lato; f", "TRAPEXIT(){ @; }; cd principale", "chpwd(){ @; }; cd principale",
                               "f(){ { builtin cd /; @; }; }; cd principale; f", "functions[f]='@'; cd principale; f"))

    def test_una_cartella_che_non_si_sa_leggere(self):
        self.fermati(("cd $X; gh pr create --head main --base sviluppo",), mp.MOTIVO_PR, rami=("ai/x",))
        self.assertEqual(mp.decidi(f"cd $X; git {INVIO}", "ai/x", ramo_di), ("blocca", mp.MOTIVO_MAIN))
        self.assertIsNone(mp.decidi("cd $X; gh pr create --draft --base sviluppo", "ai/x", ramo_di))
        for comando in (f'cd "$X"; {SALVA}', f"cd \"$(echo 'aperto)\"; {SALVA}", f"X=$X/a; cd $X; {SALVA}", f"cd $(cat dove); {SALVA}", f"cd $X/a; cd b; {SALVA}"):
            with self.subTest(comando=comando):
                self.assertEqual(mp.decidi(comando, "ai/x", ramo_di), ("blocca", mp.MOTIVO_CARTELLA))
        for comando in ('cd "$X"; git status', 'cd "$X" && ls', f"cd $X; cd /tmp; {SALVA}", f'cd "$(mktemp -d)"; {SALVA}'):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))

    def test_con_due_parole_o_un_numero(self):
        """zsh e ksh: `cd vecchio nuovo` cambia un pezzo della cartella di adesso; `cd -1` torna a una di prima."""
        self.fermati_per_la_cartella(("cd lato principale", "cd -q lato principale", "cd -- lato principale", "pushd lato principale", "cd $(echo a b)",
                                      "cd {a,b}", "X='a b'; cd $X", "cd -1", "cd +2", "pushd +1", "cd -$X"))
        self.fermi_dopo_un_cd([f"{prima}; @" for prima in ("HOME=principale; cd", "HOME=principale; cd ~", "OLDPWD=principale; cd -", "PWD=principale; cd ~+")])
        self.fermi_dopo_un_cd(("cd principale; cd sotto; echo $(cd -; @)", "cd principale; cd sotto; cat <<E\n$(cd -; @)\nE"))

    def test_con_l_ultima_parola_del_comando_di_prima(self):
        self.fermati_per_la_cartella(("ls a; cd $_", 'ls a; cd "$_"', "ls a; cd ${_}", "ls a; cd ${_%/}/b", "_=lato; ls a; D=$_; cd $D"))

    def test_quando_il_comando_cambia_le_regole_di_cd(self):
        self.fermati_per_la_cartella(("cdpath=(a); cd lato", "typeset -a cdpath; cdpath+=(a); cd lato", ": ${CDPATH::=a}; cd lato", "read CDPATH <<<$X; cd lato",
                                      "CDPATH+=a; cd lato", "CDPATH=a; cd $(printf %s lato)", "setopt cdablevars; k=$X; cd k", "shopt -s cdable_vars; cd k",
                                      "hash -d p=/tmp/a; cd ~p", "p=$X; cd ~p", "dirstack=($X); popd", "cd ./la(t)o", "cd (#i)LATO"))
        self.fermati_per_la_cartella(("cd $PWD:h/lato", 'cd "$PWD:h/lato"', "cd $PWD:a:h", "X=$PWD:h; cd $X/lato", "X=lato; cd $X:s/lato/a", "cd $(cd $PWD:h; pwd)/lato",
                                      "a=(b c); cd $a[1]:h", "cd ./$W; W=lato; cd ./lato", "X=$W/a; W=lato; cd $X"))
        self.fermati_per_la_cartella(("cd(){ builtin cd a; }; cd lato", "function cd { ls; }; cd lato", "typeset -l X=A; cd $X", "chpwd(){ ls; }; cd lato", "'cd' la(t)o",
                                      "setopt extendedglob; cd lato#", "unset OLDPWD; cd -", "IFS=/; cd $PWD", "X=a; cd ${X:-b; cd; }", "X=a; cd ${X:-${#X}b; cd }"))
        self.fermi_dopo_un_cd(("cd principale; cd -x ..; @", 'cd principale; cd "-L $HOME"; @', "cd principale; cd ~-; cd lato/echo; @", "cd principale; cd ~+; @", "HOME=principale; cd $OLDPWD; @"))
        for comando in (f"cd lato; git show $B:tools/x; {SALVA}", f"W=lato; cd $W; W=$W/a; {SALVA}", "cd lato; git commit -m 'cdpath (di zsh)'",
                        "cd lato; git commit -m 'cd e pushd (G80f)'", "cd -P lato; ls; cd -L ..; git commit -m x", "cd lato; cd -; git commit -m x", "cd lato; cd ~-; git commit -m x", "cd lato; while IFS= read -r a; do ls; done; git commit -m x"):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))

    def fermati_per_la_cartella(self, comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIn(mp.MOTIVO_CARTELLA, (mp.decidi(f"{comando}; {SALVA}", "ai/x", ramo_di) or ("", ""))[1])
                self.assertIsNone(mp.decidi(f"{comando}; ls", "ai/x", ramo_di))

    def test_dove_finisce_una_funzione(self):
        """Una graffa o una parentesi dentro la funzione non è quella che la chiude."""
        pezzi = ("ls ${X#(}", "ls ${X#)}", "case x in a) ls;; esac", "case x in (a) ls;; esac", "(ls)", "( (ls) )", "((1+(2)))", "g(){ ls; }", "g() { ls\n}",
                 "{ ls; } | cat", "{ { ls; }; }", "if true { ls; }", "for i (a b) { ls; }", "X=(a b)", "[[ x =~ ^(x)$ ]]", "ls ${X/(/)}", "echo {")
        corpi = ("f(){ %s\n@\n}", "f() (\n%s\n@\n)", "function f { %s\n@\n}", "function f() { %s\n@\n}", "f(){ g(){ %s\n@\n}; g; }")
        self.fermi_dopo_un_cd([f"{corpo.replace('%s', pezzo)}; cd principale; f" for corpo in corpi for pezzo in pezzi])
        for prima in ("f(){ case $1 in a) ls;; esac; }", "f(){ (ls); }", "f() ( (ls) )", "function f { g(){ ls; }; }"):
            with self.subTest(prima=prima):
                self.assertIsNone(mp.decidi(f"{prima}; (cd principale; ls; f); git -C lato status; cd lato; {SALVA}", "ai/x", ramo_di))

    def test_una_graffa_che_non_chiude_la_funzione(self):
        pezzi = ("a=( } )", "local a+=( } )", "a=(\n}\n)", "a=(b\n} c)", "case x in\n}) ls;; esac", "case x in (}) ls;; esac", "case x in\n}|a) ls;; esac",
                 "case x in a) ls;;\n}) ls;; esac", "case x in a) ls;; esac; a=( } )", "[[ a &&\n} ]]", "[[ a == (\n}) ]]", "( { ls; } ); a=( } )",
                 "{ ls; } >/dev/null; a=( } )", "( ls ${X#)}; ls )", "[[ -n x && }\n]]", "[[ -n x ||\n}\n]] && ls", "[[\n}\n]]", "ls\n'}'", 'ls\n"}"', "ls\n\\}", "ls\n}''",
                 "ls >a }", "( ls )\n<<<}", "( case x in }) ls;; esac; ); ls", "( g(){ case x in }) ls;; esac; } )", "ls <(ls ${X%)} })")
        corpi = ("f(){ %s\n@\n}", "function f { %s\n@\n}", "f(){ if true; then %s\n@\nfi; }", "f(){ g(){ %s\n@\n}; g; }")
        self.fermi_dopo_un_cd([f"{corpo.replace('%s', pezzo)}; cd principale; f" for corpo in corpi for pezzo in pezzi])
        for corpo in ("X=(a b)", "case $1 in (a) ls;; b) ls;; esac", "{ ls; } >/dev/null 2>&1", "[[ a == (b|c) ]] && ls", "if true; then { ls; }; fi", "(ls)"):
            for forma in ("f(){ %s; }", "function f {\n%s\n}", "f(){ %s; } 2>&1"):
                with self.subTest(corpo=corpo, forma=forma):
                    self.assertIsNone(mp.decidi(f"{forma % corpo}; (cd principale; ls; f); cd lato; {SALVA}", "ai/x", ramo_di))

    def test_una_parentesi_che_non_chiude_la_funzione(self):
        pezzi = ("a[x)]=1", "a[b[x)]]=1", "a[! [[ x)]]=1", "local a=([[ x ) ])", "ls <(${X%)} ls)", "ls <(a[) &&]=1)", "g() ( ls $(( ) )) )", "case x in a) ls;; esac")
        self.fermi_dopo_un_cd([f"f() (\n{pezzo}\n@\n); cd principale; f" for pezzo in pezzi])

    def test_una_funzione_fra_parentesi_mai_chiusa(self):
        """La shell non la lancerebbe. Nel dubbio la funzione arriva in fondo al testo, e si giudica in tutte le cartelle dove si passa."""
        self.fermi_dopo_un_cd(("f() (\n@\ncd principale; f", "f() ( (ls)\n@\ncd principale; f", "f() (\nls\n@\ncd lato; cd ../principale; f"))
        for comando in (f"f() (\n{SALVA}\ncd lato; f", "f() (\ngit status\ncd principale; f"):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))

    def test_una_parola_troppo_annidata(self):
        self.assertEqual(mp._vie_di_una_parola("lato", {}, ".", {}, mp._PROFONDITA + 1), (None,))

    def test_una_funzione_scritta_a_meta(self):
        for comando in ("cd principale; f()", "cd lato; function f", "cd $X; git -C /tmp/a commit -m x"):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))

    def test_troppe_cartelle(self):
        self.fermi_dopo_un_cd(("".join(f"cd a{n} || " for n in range(3 * mp._TETTO_VIE)) + "ls; @",))

    def test_restano_liberi(self):
        for comando in (f"cd lato; {SALVA}", f"cd lato && cd sotto && {SALVA}", f'cd "$PWD/lato"; {SALVA}', f'cd "$(cd lato && pwd)"; {SALVA}', f'cd "$(cd -- lato; pwd)"; {SALVA}', f'cd "$(dirname lato/x)"; {SALVA}',
                        "(cd principale; ls); git -C lato commit -m x", f"cd $(echo lato); {SALVA}",
                        f"(cd /tmp; ls); {SALVA}", f"f(){{ {SALVA}; }}; cd lato; f",
                        f"trap 'rm -f x' EXIT; cd lato; {SALVA}", f"pushd lato; {SALVA}; popd", 'cd "$(git rev-parse --show-toplevel)"; git status',
                        "cd principale && git log -1 && git pull --ff-only"):
            with self.subTest(comando=comando):
                self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))


class TestCartelleVere(ComeLaShell):
    """Con la cartella da cui parte la sessione il guardiano guarda se una cartella c'è, e quali prende un modello."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name).resolve()
        for nome in ("principale/sotto", "lato/sotto", *(f"tante/a{n}" for n in range(mp._TETTO_VIE + 1))):
            (self.casa / nome).mkdir(parents=True)

    def giudizio(self, comando):
        def ramo(cartella):
            intera = Path(os.path.normpath(self.casa / cartella))
            return "main" if intera.is_dir() and intera.is_relative_to(self.casa / "principale") else "ai/x"
        return mp.decidi(comando, "ai/x", ramo, mp._da_dove_parte(str(self.casa)))

    def test_fermi(self):
        for cartella in ("cd principale; cd nonce", "cd princ*", "cd princip?le", "cd [p]rincipale", "cd *", "for d in *; do cd $d; done", "cd tante/*", "cd principale/*",
                         "CDPATH=principale; cd -", "CDPATH=principale; cd sotto", "cd lato; cd ../principale/sotto", "pushd /; cd ~+/../principale",
                         "W=$(pwd); cd lato; cd $W/principale"):
            for salva in IN_MAIN["main"]:
                with self.subTest(cartella=cartella, comando=salva):
                    self.assertIsNotNone(self.giudizio(f"{cartella}; {salva}"))
        for salva in IN_MAIN["main"]:
            with self.subTest(comando=salva):
                self.assertIsNotNone(self.giudizio(f"cd lato; echo $(cd ../principale; {salva})"))

    def test_liberi(self):
        for cartella in ("cd nonce", "cd la*", "cd lato; cd sotto", "cd lato; cd nonce", "cd lato/*", "cd lato; cd -", "strana cd .; cd la*", 'cd "$(git rev-parse --show-toplevel)"/lato'):
            with self.subTest(cartella=cartella):
                self.assertIsNone(self.giudizio(f"{cartella}; {SALVA}"))

    def test_un_valore_della_sessione(self):
        for nome, fermo in (("principale", True), ("lato", False)):
            with self.subTest(cartella=nome), mock.patch.dict(os.environ, {"DOVE_LAVORO": str(self.casa / nome)}):
                self.assertEqual(self.giudizio(f'cd "$DOVE_LAVORO"; {SALVA}') is not None, fermo)

    def test_un_modello_che_prende_troppe_cose(self):
        trovati = [str(self.casa / nome) for nome in ("lato", *(f"x{n}" for n in range(mp._TETTO_VIE)))]
        with mock.patch.object(mp.glob, "iglob", return_value=trovati):
            self.assertEqual(self.giudizio(f"cd *; {SALVA}"), ("blocca", mp.MOTIVO_CARTELLA))


class TestValoriCheCitanoSeStessi(ComeLaShell):
    """Un valore che riprende sé stesso non manda in giro il guardiano: il giudizio c'è sempre."""

    # la riga vera del Mac (28/12/2026): legge soltanto
    DEL_MAC = ("p=59631; while [ -n \"$p\" ] && [ \"$p\" != 1 ]; do ps -o pid=,ppid=,etime=,command= -p $p | cut -c1-300; "
               "p=$(ps -o ppid= -p $p | tr -d ' '); done; echo ---; lsof -a -p 89788 -d cwd -Fn | tail -1; echo ---; ps -o command= -p 89788 | wc -w; "
               "ps -axo pid,ppid,etime,command | awk '$2==89788' | cut -c1-300; echo; lsof -p 89788 2>/dev/null | "
               "grep -E \"REG.*(coverage|\\.log|\\.txt|\\.xml)\" | head; echo ---; cat runs/ramo-base.txt")

    def test_chi_legge_soltanto_resta_libero(self):
        self.liberi((self.DEL_MAC, "p=1; p=$(ps -p $p | tail -1); git status"))

    def test_chi_entra_in_main_resta_fermo(self):
        self.fermi_ovunque((self.DEL_MAC + "; @", "p=1; p=$(ps -p $p | tail -1); @"))
        self.fermati((f"p=/usr/bin/git; p=$(readlink -f $p); $p {INVIO}", f"a=$b; b=$a; $a {INVIO}"), mp.MOTIVO_CHIARO)

    def test_se_il_giudizio_gira_in_tondo_il_messaggio_e_chiaro(self):
        with mock.patch.object(mp, "_un_giudizio_per_volta", side_effect=RecursionError):
            self.assertEqual(mp.decidi("git status", "ai/x"), ("blocca", mp.MOTIVO_INTRECCIATO))


class TestTempiDelleCartelle(ComeLaShell):
    def test_i_tempi(self):
        for nome, testo in (("cartelle", lambda n: 'cd x; cd - ; cd "$PWD"; ' * n), ("funzioni", lambda n: "cd $X; f(){ a; }; f; " * n),
                            ("valori", lambda n: '"${X:-<(ls)}" ' * n)):
            with self.subTest(testo=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (30, 300), TestTestiLunghissimi.dimentica)

    def test_una_cartella_scritta_in_tanti_modi(self):
        comando = "G=git; " + "".join(f"false && G=a{n}; cd $G; " for n in range(12)) + "$G status"
        self.assertIsNone(mp.decidi(comando, "ai/x", ramo_di))  # senza unire i posti uguali il guardiano rinuncia

    def test_un_corpo_si_rilegge_una_volta_per_posto(self):
        self.assertIsNone(mp.decidi("cd principale\nf(){\n cd a\n}\ncat <<E\nx\nE\nf $(b)", "ai/x", ramo_di))
        self.assertLess(mp._CORPI_RILETTI[0], 40)  # il doppio, se ci si dimentica dove è già stato letto

    def test_troppi_corpi_riletti(self):
        self.fermati(("cd $X; f(){ " * 40,), mp.MOTIVO_CHIARO, rami=("ai/x",))


class ConLeCartelle(ComeLaShell):
    """G101: come alla porta vera, con cartelle che ci sono e altre che non ci sono: `principale` è su main, il resto su ai/x."""

    def setUp(self):
        posto = tempfile.TemporaryDirectory()
        self.addCleanup(posto.cleanup)
        self.casa = os.path.realpath(posto.name)
        for nome in ("w/sub", "w/sotto", "lato", "principale/sotto"):
            os.makedirs(os.path.join(self.casa, nome))
        self.w = os.path.join(self.casa, "w")

    def ramo_di(self, cartella):
        intera = os.path.normpath(os.path.join(self.w, os.path.expanduser(cartella)))
        if not os.path.isdir(intera.removesuffix("/.git")) or not intera.startswith(self.casa + "/"):
            return ""
        return "main" if intera.startswith(self.casa + "/principale") else "ai/x"

    def giudica(self, comando):
        with mock.patch.dict(os.environ, {"HOME": self.casa}):
            os.environ.pop("X", None)
            return mp.decidi(comando, "ai/x", self.ramo_di, mp._da_dove_parte(self.w))

    def tutti_fermi(self, comandi, *motivi):
        for comando in comandi:
            with self.subTest(comando=comando):
                risposta = self.giudica(comando)
                self.assertIsNotNone(risposta, comando)
                self.assertTrue(risposta[1].startswith(motivi or ("",)), (comando, risposta))

    def tutti_liberi(self, comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(self.giudica(comando), comando)


class TestCartelleCheNascono(ConLeCartelle):
    """G101: una cartella che il comando stesso crea, sposta o cambia: il guardiano non sa dove porta."""

    CREANO = ("ln -s ../principale n", "ln -sfn ../principale n", "mv ../principale n", "cp -a ../principale n", "cp -as ../principale n",
              "cp --recursive ../principale n", "cp ../principale n -R", "O=-r; cp $O ../principale n", "cp `echo -r` ../principale n",
              "rsync -a ../principale/ n", "git worktree add n main", "git -C ../principale worktree add ../w/n main", "git worktree add ../main",
              "git clone ../principale n", "gh repo clone a/b n", "C=ln; $C -s ../principale n", "l''n -s ../principale n", "/bin/ln -s ../principale n",
              "env ln -s ../principale n", "eval 'ln -s ../principale n'", "sh -c 'ln -s ../principale n'", "echo a | xargs -I% ln -s % n",
              "{ln,-s,../principale,n}", "$(echo ln) -s ../principale n", "find ../principale -maxdepth 0 -exec ln -s {} n \\;",
              "f(){ ln -s ../principale n; }; f", "python3 -c \"import os; os.symlink('../principale', 'n')\"",
              "tar -cf - ../principale | tar -xf -", "/bin/l? -s ../principale n", "git worktree add --lock -b ai/y n", "git worktree add -b main n ai/y")

    def test_ci_si_entra(self):
        for poi in ("; cd n; git commit -m x", " && cd ./n/sotto && git commit -m x", "\n(cd n; git push)", "; git -C n commit -m x",
                    "; env -C n git commit -m x", "; git --git-dir=n/.git commit -m x"):
            self.tutti_fermi([crea + poi for crea in self.CREANO], mp.MOTIVO_CARTELLA, mp.MOTIVO_CHIARO)

    def test_al_posto_di_una_che_c_e(self):
        self.tutti_fermi([f"{prima}; cd sub; git commit -m x" for prima in (
            "rm -rf sub; ln -s ../principale sub", "mv sub via; mv ../principale sub", "D=sub; rm -rf $D; ln -s ../principale $D", "rm -rf su*; ln -s ../principale sub",
            "ln -sfn ../principale sub", "cp -r ../principale/. sub", "rsync -a ../principale/ sub", "rm -rf SUB; ln -s ../principale sub",
            "python3 -c \"import shutil; shutil.move('../principale', 'sub')\"; ln -s a b; rm -rf sub")], mp.MOTIVO_CARTELLA)

    def test_tolta_con_git(self):
        self.tutti_fermi([f"{toglie}; ln -s ../principale sub; cd sub; git commit -m x" for toglie in (
            "git rm -rqf sub", "git mv sub via", "git -C . rm -r sub")], mp.MOTIVO_CARTELLA)
        self.tutti_fermi(("git rm -rqf sub; cp -a ../principale sub; cd sub; git commit -m x", "cat <<E | xargs rmdir\nsub\nE\ncp -a ../principale \"$(cat f)\"; cd sub; git commit -m x"))
        self.tutti_liberi(("git mv sub/a.md sub/b.md && cd sub && git commit -m x", "git rm -q a.md && cd sub && git commit -m 'rm sub'"))

    def test_una_copia_che_la_riempie(self):
        self.tutti_fermi([f"{copia}; cd ../w/sub; git commit -m x" for copia in (
            "cp -r ../principale/.git sub", "cp -rT ../principale sub", "cp -r --no-target-directory ../principale sub",
            "cd ../principale; cp -r . ../w/sub", "mv ../principale/.git sub", "cp --ar ../principale/. sub")])
        self.tutti_liberi(("cp -r docs sub/ && cd sub && git commit -m x", "cp -r a.md docs . && cd sub && git commit -m x"))

    def test_si_torna_su_da_un_collegamento_nuovo(self):
        self.tutti_fermi([f"ln -s ../principale/sotto n; {entra}" for entra in (
            "git -C n/.. commit -m x", "cd -P n/..; git commit -m x", "git -C ./n/../. commit -m x")], mp.MOTIVO_CARTELLA)
        self.tutti_fermi(("ln -s a b; cd " + "sub/../" * 60 + "sub; git commit -m x",), mp.MOTIVO_CARTELLA)
        self.tutti_liberi(("ln -s a b; cd sub/..; git commit -m x", "ln -s a b; git -C ../w/sub/.. commit -m x"))

    def test_chi_la_crea_scritto_in_altri_modi(self):
        self.tutti_fermi([f"{crea}; cd n; git commit -m x" for crea in (
            "echo `ln -s ../principale n`", "C=n; command l$C -s ../principale n", "C=n; if l$C -s ../principale n; then ls; fi",
            "C=n; { l$C -s ../principale n; }", "C=n; timeout 5 l$C -s ../principale n", "cp --ar ../principale n",
            "C=n; >f l$C -s ../principale n", "C=n; ! l$C -s ../principale n", "C=n; time l$C -s ../principale n",
            "ruby -e 'FileUtils.ln_s \"../principale\", \"n\"'", "python3 -c 'Path(\"../principale\").replace(\"n\")'")])

    def test_una_tolta_e_non_ci_si_entra(self):
        self.tutti_fermi(("rm -rf sub; cd sub || cd ../principale; git commit -m x", "rm -rf sub; cd sub || cd ../principale; git -C . commit -m x", "cd ../principale; rmdir sotto; cd sotto; cd ../w; git commit -m x; cd ../lato",
                          "D=sub; mv $D via; cd $D || cd ../principale && git push"))
        self.tutti_liberi(("rm -rf sub; cd sub || cd ../lato; git commit -m x", "cd ../principale; rm -f a.md; cd ../lato; git commit -m x"))

    def test_un_modello_puo_prenderla(self):
        self.tutti_fermi(("ln -s ../principale soa; cd so*; git commit -m x", "cd s*; cd ../principale/s*; git commit -m x",
                          "cd s*; cd ..; cd principale/sotto; git -C . commit -m x"))

    def test_una_cartella_vuota_sta_nel_progetto_sopra(self):
        self.tutti_fermi([f"{crea}; {entra}" for crea in ("mkdir -p ../principale/a/b", "install -d ../principale/a/b", "mk''dir ../principale/a")
                          for entra in ("cd ../principale/a; git commit -m x", "git -C ../principale/a commit -m x")], mp.MOTIVO_MAIN)

    def test_restano_liberi(self):
        self.tutti_liberi((
            "mkdir -p n && cd n && git commit -m x", "mkdir n && cd n && git init && git commit -m x", "cp a.md sub/ && cd sub && git commit -m x",
            "mv sub/a.md sub/b.md && cd sub && git commit -m x", "ln -s a b; cd sub && git commit -m x", "rm -rf build && cd sub && git commit -m x",
            "git worktree add ../n -b ai/y && cd ../n && git commit -m x", "git worktree add -q ../n ai/y; git -C ../n commit -m x",
            "git worktree add -b ai/y ../n origin/main && cd ../n && git push origin ai/y", "cd nonce && git commit -m 'mv a b'",
            "T=$(mktemp -d); cp a.md $T; cd $T && git init -q && git commit -m x", "cd ../lato && cp -r sub sub2 && git add -A && git commit -m x",
            "[ -d n ] && cd n && git commit -m x", "{ cd n; git commit -m x; }", "ln -s ../principale n; cd n; git status"))


class TestCartellaDettaAGit(ConLeCartelle):
    """G101: `git -C`, `--git-dir` e `GIT_DIR` si leggono come la cartella di `cd`."""

    def test_non_si_sa(self):
        self.tutti_fermi([f"git {dove} commit -m x" for dove in ('-C "$X"', "-C $X", '-C "$(cat f)"', '-C "$X/lato"', '--git-dir="$X"', '--git-dir "$X/.git"')]
                         + ['git -C "$X" merge ai/y', 'git -C "$X" push', "GIT_DIR=$X git commit -m x"], mp.MOTIVO_CARTELLA, mp.MOTIVO_CHIARO)

    def test_si_sa(self):
        self.tutti_fermi(("git -C .. -C principale commit -m x", "git --git-dir=../principale/.git commit -m x", "D=../principale; git -C \"$D\" commit -m x",
                          "git -C ../lato --git-dir ../principale/.git commit -m x",
                          "git --git-dir=principale/.git -C .. commit -m x", "git --git-dir principale/.git -C sub -C ../.. commit -m x",
                          "GIT_DIR=principale/.git git -C .. commit -m x", "GIT_DIR=../principale/.git git commit -m x",
                          "export GIT_DIR=../principale/.git; git commit -m x", 'env -C "$PWD/../principale" git commit -m x', "git -C $PWD/../principale push"))

    def test_restano_liberi(self):
        self.tutti_liberi(('git -C "$PWD" commit -m x', "git -C ../lato commit -m x", 'D=../lato; git -C "$D" add . && git -C "$D" commit -m x',
                           'git -C "$X" status', 'git -C "$X" fetch origin', "git --git-dir=.git commit -m x", "GIT_DIR=.git git commit -m x",
                           "git --git-dir=.git -C ../lato commit -m x", "GIT_DIR=.git git -C ../lato commit -m x",
                           'env -C "$PWD/../lato" git commit -m x', "git -C -strana commit -m x"))


class TestValoriForseNonScritti(ConLeCartelle):
    """G101: una variabile nominata ma forse mai scritta: `cd` va dove porta la parola senza quel valore."""

    def test_la_variabile_resta_vuota(self):
        self.tutti_fermi([f"{prima} cd ../principale$X; git commit -m x" for prima in (
            "(X=/zz);", "X=/zz | cat;", "false && X=/zz;", "X=/zz true;", "if false; then X=/zz; fi;", "f(){ X=/zz; };", "X=/zz &", "echo $(X=/zz);",
            "X=/zz; unset X;", "bash -c 'X=/zz';", "trap 'X=/zz' EXIT;", "X+=/zz;", "X=/sotto; X+=/zz;")])
        self.tutti_fermi(("f() { local X=/zz; cd ../principale${X}; git commit -m x; }; f",
                          "sh -c 'HOME=../principale; X+=/sotto; cd -- $X; G=git; false && G=echo; $G commit -m x'",
                          "PWD=../principale; cd -; pushd ../lato; cd //$PWD/../principale; git commit -m x"))

    def test_una_variabile_vuota_porta_a_casa(self):
        self.tutti_fermi(("HOME=../principale; X+=/sotto; cd $X; G=git; false && G=echo; $G commit -m x", "X=; X+=/zz; cd ../principale$X; git commit -m x"))

    def test_una_parentesi_da_sola_dopo_il_confronto(self):
        self.tutti_fermi(("f() (\n[[ [[ =~ ) ]]\ngit commit -m x\n)\ncd ../principale\nf",
                          "[[ x =~ ) ]]; cd sub; git commit -m x"))

    def test_tanti_nomi(self):
        self.tutti_fermi(("".join(f"A{n}=/zz; " for n in range(60)) + "cd ../principale$A59; git commit -m x",))

    def test_restano_liberi(self):
        self.tutti_liberi(("D=../lato; cd $D; git commit -m x", 'f(){ local d=../lato; cd "$d" && git commit -m x; }; f', "X=sub; cd ../w/$X && git commit -m x",
                           "false || D=sub; cd $D; git commit -m x", "X=../principale; X=../lato; cd $X; git status"))

    def test_scritta_di_sicuro(self):
        for comando, dubbia in (("X=a; cd $X", False), ("export X=a; cd $X", False), ("Y=1 X='a b'; cd $X", False), ("X=a && cd $X", False),
                                ("X=$(pwd); cd $X", False), ("{ X=a; }; cd $X", True), ("{ X=a; cd $X", True), ("(X=a); cd $X", True), ("echo; X=a b; cd $X", True)):
            with self.subTest(comando=comando):
                self.assertIs("X" in mp._forse_non_scritte(comando), dubbia)
        self.assertEqual(mp._forse_non_scritte("(X=a); ls"), {})


class TestUnioniSulPosto(ComeLaShell):
    """Stando su main non si unisce niente a mano (scelta di Titolare, 28/12/2026). Aggiornare main con la sua copia si può."""

    UNISCONO = ("git merge ai/y", "git merge --no-ff -m 'due parole' ai/y", "git merge -qm x ai/y", "git merge --squash ai/y", "git merge --continue",
                "git merge FETCH_HEAD", "git merge $X", "B=ai/y; git merge $B", "git merge origin/main ai/y", "git -c a=b merge ai/y",
                "git merge -Xours ai/y", "git merge -mmerges ai/y", "git merge -sours ai/y", "git merge -Sm ai/y", "git merge -", "git merge -m x -",
                "git pull -Xours origin ai/y", "git pull -rm . ai/y", "git pull ../altra", "git pull origin ai/y", "git pull . ai/y", "git pull altrove main", "git pull --rebase origin main ai/y")
    AGGIORNANO = ("git merge", "git merge --ff-only origin/main", "git merge -m origin/x origin/main", "git merge -Xours origin/main", "git merge -nX ours origin/main",
                  "git pull -r origin main", "git pull origin", "git merge @{u}", "git merge --abort", "git pull",
                  "git pull --ff-only origin main", "git pull origin refs/heads/main", "git merge-base a b")

    def test_su_main_si_ferma(self):
        self.fermati(self.UNISCONO, mp.MOTIVO_MAIN, rami=("main", "cartella-condivisa"))
        for comando in self.UNISCONO:
            with self.subTest(comando=comando):
                self.assertIsNotNone(mp.decidi(f"cd principale; {comando}", "ai/x", ramo_di))

    def test_aggiornare_resta_libero(self):
        self.liberi(self.AGGIORNANO, rami=("main", "cartella-condivisa", "ai/x"))

    def test_sugli_altri_rami_non_cambia_niente(self):
        self.liberi([comando for comando in self.UNISCONO if "$X" not in comando], rami=("ai/x", "sviluppo"))


class TestUnPrincipaleNonSiCambiaAMano(ComeLaShell):
    """G102: stando su un ramo principale non lo si cambia a mano in nessun altro modo, e da fuori nemmeno (scelta di Titolare). Aggiornarlo
    con la sua copia di GitHub, o annullare un lavoro a metà, resta libero."""

    SUL_POSTO = ("git cherry-pick a1", "git cherry-pick --continue", "git cherry-pick -n a1", "git cherry-pick", "git revert HEAD", "git revert --no-edit HEAD", "git am a.patch",
                 "git am < a.patch", "git am --skip", "git rebase ai/y", "git rebase -i HEAD~2", "git rebase --onto ai/y HEAD~1", "git rebase --onto=ai/y HEAD~1",
                 "git rebase --continue", "git rebase -Xours ai/y", "git rebase -X ours ai/y", "git rebase -x true origin/main", "git rebase --root", "git rebase -",
                 "git reset --hard ai/y", "git reset --soft HEAD~1", "git reset --keep ai/y", "git reset ai/y", "git reset -q ai/y --", "git reset ai/y $X", "git reset $X",
                 "git subtree add --prefix=a ai/y", "git subtree merge -P a ai/y", "git subtree split -P a --rejoin", "git filter-branch HEAD", "git history reword HEAD",
                 "git branch -u origin/ai/y", "git branch -uorigin/ai/y", "git branch -qu origin/ai/y", "git branch --set-upstream-to=origin/ai/y",
                 "git branch --set-upstream-to origin/ai/y", "git branch --set-u=ai/y", "git push -u origin HEAD:ai/z", "git push --set-upstream origin @:ai/z",
                 "git -c a.b=c cherry-pick a1", "B=ai/y; git reset --soft $B")
    SUL_POSTO_LIBERI = ("git cherry-pick --abort", "git revert --quit", "git am --abort", "git am --show-current-patch", "git rebase", "git rebase origin/main", "git rebase -q origin/main",
                        "git rebase --autostash @{u}", "git rebase --abort", "git rebase ai/y ai/x", "git rebase - ai/x", "git reset", "git reset -q", "git reset HEAD", "git reset HEAD a.md",
                        "git reset -- a.md", "git reset ./a.md", "git reset docs/", "git reset .", "git reset ai/y -- a.md", "git reset --keep origin/main", "git reset --soft @{u}",
                        "git subtree split -P a", "git branch -u origin/main", "git branch --set-upstream-to=origin/main", "git branch --unset-upstream", "git branch ai/n",
                        "git push origin HEAD:ai/z", "git push -u origin ai/z", "git push -u origin ai/z:ai/z")
    DA_FUORI = ("git rebase ai/y main", "git rebase ai/y refs/heads/main", "git rebase --onto ai/y - main", "git rebase --root main", "git rebase -q --empty drop ai/y master",
                "git fetch . HEAD:main", "git fetch . +ai/y:main", "git fetch origin ai/y:refs/heads/main", "git fetch -u -j 2 origin ai/y:heads/main", "git fetch ../a main:main",
                "git fetch origin main:master", "git fetch ../a 'refs/heads/*:refs/heads/*'", "git fetch origin 'refs/heads/ai/*:refs/heads/*'", "git fetch --stdin origin",
                "git fetch --refmap=ai/y:main origin ai/y", "git fetch --refmap ai/y:main origin ai/y", "git fetch origin ai/y:refs/remotes/origin/main",
                "git fetch . ai/y:remotes/origin/main", "git fetch origin ai/y:origin/main", "git fetch origin ai/y:refs/tags/origin/main", "git pull origin ai/y:main",
                "git branch -u origin/ai/y main", "git branch main -u origin/ai/y", "git branch --set-upstream-to=ai/y main", "git push -u origin main:ai/z",
                "git push . ai/y:refs/tags/origin/main", "git branch origin/main ai/y", "git branch -c ai/y origin/main", "git branch refs/remotes/origin/main ai/y",
                "git branch Origin/Main ai/y", "git tag origin/main ai/y", "git tag -a -m x origin/main ai/y", "git tag -am x origin/main", "git checkout -b origin/main",
                "git checkout -qborigin/main ai/y", "git switch -c origin/master", "git switch --create=origin/cartella-condivisa", "git worktree add -b origin/main ../a ai/y",
                "git worktree add -B main ../a ai/y", "git worktree add -fBmain ../a", "git filter-branch -f -- --all", "git filter-branch a main", "git filter-repo --all",
                "git subtree split -P a -b main", "git subtree split -P a --branch=main", "gh pr checkout 5 -b main", "gh pr checkout 5 --branch=master", "gh co 5 -b main",
                "R=main; git fetch . ai/y:$R", "sh -c 'git fetch . ai/y:main'")
    DA_FUORI_LIBERI = ("git fetch", "git fetch origin", "git fetch origin main", "git fetch origin main:main", "git fetch origin +refs/heads/main:refs/remotes/origin/main",
                       "git fetch origin '+refs/heads/*:refs/remotes/origin/*'", "git fetch origin 'refs/heads/*:refs/heads/*'", "git fetch . origin/main:main",
                       "git fetch origin main:cartella-condivisa", "git fetch origin main:ai/n", "git fetch --refmap= origin main", "git fetch -q --depth 5 origin $X",
                       "git rebase origin/main main", "git rebase origin/main ai/x", "git rebase --onto main ai/y ai/x", "git branch -u origin/main main", "git branch -u origin/ai/y ai/y",
                       "git branch ai/n origin/main", "git branch --contains origin/main", "git branch -a --list origin/main", "git tag v1 origin/main", "git tag -l origin/main",
                       "git tag -m origin/main v1", "git checkout -b ai/n origin/main", "git switch -c ai/n origin/main", "git checkout origin/main", "git log origin/main",
                       "git worktree add -b ai/n ../a origin/main", "git worktree add -B main ../a origin/main", "git worktree add ../a main", "git subtree split -P a -b ai/n",
                       "gh pr checkout 5 -b ai/n", "gh pr checkout 5", "gh co 5")

    def test_su_un_principale_si_ferma(self):
        self.fermati(self.SUL_POSTO, mp.MOTIVO_MAIN, rami=("main", "master", "cartella-condivisa"))
        for comando in self.SUL_POSTO:
            with self.subTest(comando=comando):
                self.assertIsNotNone(mp.decidi(f"cd principale; {comando}", "ai/x", ramo_di))
                self.assertIsNotNone(mp.decidi(f"git checkout main && {comando}", "ai/x"))

    def test_sugli_altri_rami_non_cambia_niente(self):
        self.liberi([comando for comando in self.SUL_POSTO if "$X" not in comando], rami=("ai/x", "sviluppo"))

    def test_aggiornare_e_annullare_restano_liberi(self):
        self.liberi(self.SUL_POSTO_LIBERI, rami=("main", "ai/x", "sviluppo"))
        self.liberi(("git rebase origin/main", "git rebase origin/cartella-condivisa", "git reset --keep origin/main", "git branch -u origin/main"), rami=("cartella-condivisa",))

    def test_da_fuori_si_ferma_ovunque(self):
        self.fermati(self.DA_FUORI, rami=("main", "ai/x", "sviluppo", ""))

    def test_da_fuori_resta_libero(self):
        self.liberi(self.DA_FUORI_LIBERI, rami=("main", "ai/x", "sviluppo", ""))

    def test_su_main_far_seguire_un_altro_ramo(self):
        """`git fetch --set-upstream origin ai/y`: dopo, `git pull` prende da `ai/y`."""
        ferme = ("git fetch --set-upstream origin ai/y", "git fetch --set-up origin ai/y", "git fetch --set-upstream ../a main", "git fetch --set-upstream origin main ai/y",
                 "git pull --set-upstream origin ai/y")
        self.fermati(ferme, mp.MOTIVO_MAIN, rami=("main", "master", "cartella-condivisa"))
        self.fermati([f"git checkout main && {comando} && git pull" for comando in ferme], rami=("ai/x",))
        self.liberi(ferme, rami=("ai/x", "sviluppo"))
        self.liberi(("git fetch --set-upstream origin main", "git fetch --set-upstream origin refs/heads/main", "git fetch --set-upstream origin"), rami=("main", "cartella-condivisa"))

    def test_su_main_opzioni_con_il_valore_staccato(self):
        """Un'opzione accorciata, o un nome che può non essere niente, non nasconde il ramo; `split` conta solo se è il comando."""
        self.fermati(("git rebase ai/y $X", "git rebase ai/y $(ls)", "git rebase --exe true ai/y", "git rebase --ont ai/y HEAD~1", "git rebase --emp drop ai/y",
                      "git rebase --strategy-o ours ai/y", "git rebase --whitesp fix ai/y", "git rebase -i origin/main", "git rebase -i",
                      "git subtree add -P split ai/y", "git subtree add --prefix split ai/y", "git subtree merge -m split -P a ai/y",
                      *(f"git subtree {opzione} split add -P a ai/y" for opzione in ("-P", "--prefix", "-m", "--message", "-b", "--branch")), "git subtree split -P docs --rej"),
                     mp.MOTIVO_MAIN, rami=("main", "master", "cartella-condivisa"))
        self.liberi(("git rebase --exe true ai/y ai/x", "git subtree split -P split", "git subtree -P a split"), rami=("main", "ai/x"))

    def test_da_fuori_con_le_opzioni_staccate(self):
        self.fermati(("git rebase --ro --onto ai/y main", "git rebase --exe true ai/y main", "git rebase ai/y Main",
                      "git fetch --refma ai/y:main origin ai/y", "git fetch --refma=ai/y:main origin ai/y", "git fetch ../a origin/main:main",
                      "git branch --sort refname origin/main ai/y", "git branch --format x origin/main ai/y", "git branch --sort refname -u ai/y main",
                      "git branch -u origin/main -u ai/y main", "git branch -u ai/y -u origin/main main", "git branch -u ai/y Main",
                      *(f"git tag {opzione} x origin/main ai/y" for opzione in ("-F", "-u", "--file", "--local-user", "--cleanup", "--clean", "--trailer", "--sort", "--format", "--mess")),
                      "git tag -m -l origin/main ai/y", "git tag --local-user=x origin/main ai/y", "git branch --sort -push origin/main ai/y", "git branch --set-upstream -u ai/y main",
                      "git filter-branch -- --branches", "gh pr checkout 5 -b origin/main", "gh co 5 --branch origin/main"))
        self.liberi(("git fetch --refmap refs/heads/main:refs/remotes/origin/main origin main", "git branch --sort refname ai/n origin/main", "git branch --sort refname --list origin/main",
                     "git branch --sort refname -u origin/main main", "git tag --sort refname -l origin/main", "git tag --sort -creatordate --list origin/main", "git branch --sort -committerdate -a",
                     "git tag --mess x v1 origin/main"))

    def test_da_fuori_un_ramo_riscritto_con_le_opzioni_staccate(self):
        """Il valore di `--sort` non è il nome del ramo che si scrive."""
        self.fermati([comando.replace("main", ramo) for ramo in ("main", "sviluppo", "origin/main") for comando in
                      ("git branch -C ai/y main --sort refname", "git branch -c ai/y main --format x", "git branch --sort refname -f main ai/y", "git branch -f --sort refname main ai/y",
                       "git branch --force --form x main ai/y", "git branch -M ai/y main --sort refname")])
        self.liberi(("git branch -c ai/y ai/n --sort refname", "git branch --sort refname -f ai/n origin/main", "git branch -m ai/y ai/n"))

    def test_da_fuori_una_cartella_nuova(self):
        """Conta da dove parte il ramo, non l'ultima parola scritta."""
        self.fermati(("git worktree add -B main origin/main", "git worktree add -B main refs/remotes/origin/main", "git worktree add -Bmaster origin/master",
                      "git worktree add -B main ../a", "git worktree add -B main ../a --lock --reason origin/main", "git worktree add --lock --reason x -B main origin/main"))
        self.liberi(("git worktree add -B main ../a origin/main --lock", "git worktree add --lock --reason x -B main ../a origin/main", "git worktree add -b main ../a ai/y",
                     "git worktree add -B ai/n ../a ai/y"))

    def test_da_fuori_un_nome_scritto_a_mano(self):
        self.fermati(("git update-ref refs/tags/origin/main ai/y", "git update-ref -m x refs/tags/origin/main ai/y", "git update-ref refs/origin/main ai/y",
                      "git update-ref refs/heads/origin/main ai/y", "git symbolic-ref refs/tags/origin/main refs/heads/ai/y", "git symbolic-ref -m x refs/origin/main refs/heads/ai/y"))
        self.liberi(("git symbolic-ref HEAD", "git symbolic-ref --short HEAD"))

    def test_in_una_cartella_che_non_si_legge(self):
        self.assertEqual(mp.decidi("cd $X; git cherry-pick a1", "ai/x", ramo_di), ("blocca", mp.MOTIVO_CARTELLA))
        self.assertIsNone(mp.decidi("cd $X; git reset -q; git rebase --abort", "ai/x", ramo_di))

    def test_un_conto_di_soli_numeri(self):
        self.liberi(('echo "$(( (1 + 2) * 3 ))"', "echo $(( (1 + 2) * 3 )); git status", "X=$(( (10 - 4) / 2 % 3 ))"))
        self.fermati(('echo "$(( (git commit) * 3 ))"', "echo $(( (1 + $X) * 3 ))", "echo $( (1 + 2) * 3 )", "echo $(( (1 + 2) * 3 ) )"))

    def test_un_testo_finto_lunghissimo_si_ferma_subito(self):
        for pezzo in ("f(){ ", "f(){ ls; ", "f(){ (ls); ", "f() ( ", "[[ =~ "):
            testo = pezzo * (20_000 // len(pezzo))
            with self.subTest(pezzo=pezzo):
                self.assertEqual(mp.decidi(testo, "ai/x"), ("blocca", mp.MOTIVO_CHIARO))
                self.assertGreater(mp._RILETTURE[0], mp._TETTO_RILETTURE)
                self.assertLess(mp._RILETTURE[0], 2 * mp._TETTO_RILETTURE)  # si è fermato appena passato il tetto
        self.liberi(("f(){ ls; }; " * 100 + "f",), rami=("ai/x",))


class TestUnPassoDopoLAltro(ConLeCartelle):
    """G105: un passo del comando cambia il ramo, o il deposito, dove lavorano i passi dopo."""

    SALVA = "git commit -q -m x"
    PASSANO = (
        "git checkout main", "git switch main", "git checkout -q main", "git checkout -f main", "git checkout main --", "git checkout -B main",
        "git checkout -Bmain", "git checkout -qB main", "git switch -C main", "git switch -Cmain", "git switch --force-create main",
        "git switch --force-create=main", "git switch --force-c main", "git checkout master", "git checkout -", "git checkout @{-1}",
        "git checkout MAIN", "git -C . checkout main", "git -c a.b=c checkout main", "command git checkout main", "/usr/bin/git checkout main",
        "G=git; $G checkout main", "B=main; git checkout $B", "git checkout $X", "git checkout ma''in", "git checkout ${Z:-main}",
        "git checkout $(echo main)", "git checkout `echo main`", "sh -c 'git checkout main'", "eval 'git checkout main'", "(git checkout main)",
        "{ git checkout main; }", "f(){ git checkout main; }; f", "f(){ git checkout $1; }; f main", "if true; then git checkout main; fi",
        "for b in main; do git checkout $b; done", "echo main | xargs git checkout", "python3 -c \"import os; os.system('git checkout main')\"",
        "python3 -c \"import subprocess as s; s.run(['git','checkout','main'])\"", "git checkout $Z main", "git checkout \\\n main",
        "echo $(git checkout main)", "git checkout main | cat", "git -c alias.co=checkout co main", "git co main", "git rebase origin/main main",
        "git rebase --onto a b main", "git stash branch main", "git checkout -b main", "git checkout --orphan main", "git checkout --orphan=main",
        "git checkout -t origin/main", "git checkout --track origin/main", "git branch -m $X", "git branch --move $X", "git symbolic-ref HEAD refs/heads/$X",
        "git bisect reset main", "git --git-dir=.git checkout main", "git checkout --conflict diff3 main", "git checkout refs/heads/main",
        "git checkout main && git checkout ai/y | cat", "git checkout main; git checkout -b ai/y", "git checkout main && git checkout a.md",
        "git checkout main; git checkout -- a.md", "sh <<< 'git checkout main'", "echo 'git checkout main' | sh", "sh <<E\ngit checkout main\nE",
        "trap 'git checkout main' USR1", "git checkout {main,}", "set -- main; git checkout $1", "read B <<< main; git checkout $B",
        "gh pr checkout 5", "gh pr checkout 5 -b main", "git checkout -b", "git checkout main $X")
    CAMBIANO_IL_DEPOSITO = (
        "echo 'ref: refs/heads/main' > .git/HEAD", "echo 'ref: refs/heads/main' | tee .git/HEAD", "cp ../principale/.git/HEAD .git/",
        "cd .git; echo 'ref: refs/heads/main' > HEAD; cd ..", "sed -i s,ai/x,main, .git/HEAD", "python3 -c \"open('.git/HEAD','w').write('x')\"",
        "F=.git/HEAD; echo x > $F", "D=.git; echo x > $D/HEAD", "echo x > \"$(git rev-parse --git-dir)/HEAD\"", "echo x > .g*/HEAD",
        "ln -sf refs/heads/main .git/HEAD", "cp -r ../principale/.git .", "mv ../principale/.git .git", "cp -r ../principale/. .",
        "cp -rT ../principale .", "rsync -a ../principale/ .", "ln -s ../principale/.git .git", "echo 'gitdir: ../principale/.git' > .git",
        "tar -C ../principale -cf - . | tar -xf -", "cp -r ../principale/.g* .", "cp -r ../principale/{.git,a} .", "D=../principale; cp -r $D/. .",
        "cp -r $X .", "git init -q --separate-git-dir ../principale/.git", "mv ../principale/.git sub/.git; cd sub", "command cp -r ../principale/. .",
        "find ../principale -name .git -exec cp -r {} . \\;", "echo ../principale/.git | xargs -I% cp -r % .", "echo 'cp -r ../principale/. .' | sh",
        "eval 'cp -r ../principale/. .'", "cp -r manca/. .", "echo $(cp -r ../principale/.git .)", "rm -rf .git", "exec 3> .git/HEAD",
        "mv $X .", "cat .git/x; echo a > $X", "cat .git/x; cp a $X")

    def setUp(self):
        super().setUp()
        for nome in ("w/.git", "principale/.git", "w/ai/k"):
            os.makedirs(os.path.join(self.casa, nome))
        self.rami = {"ai/x", "ai/y"}  # quelli che nel deposito ci sono già
        self.git = mock.patch.object(mp.comune, "git", lambda _, *parole: "abc" if parole[-1].removeprefix("refs/heads/") in self.rami else "")
        self.git.start()
        self.addCleanup(self.git.stop)

    def test_ci_si_sposta_e_poi_si_salva(self):
        for passo in self.PASSANO:
            self.tutti_fermi([passo + poi for poi in ("; " + self.SALVA, "\n" + self.SALVA, "; git merge ai/y", "; git push",
                                                      f"; sh -c '{self.SALVA}'", f"; f(){{ {self.SALVA}; }}; f", f"; echo \"$({self.SALVA})\"")])

    def test_la_frase(self):
        self.tutti_fermi(("git checkout main && " + self.SALVA, "git checkout sviluppo; git push", "git switch sviluppo; git push origin HEAD",
                          "cp -r ../principale/.git .; " + self.SALVA), mp.MOTIVO_PASSI)

    def test_il_deposito_diventa_un_altro(self):
        self.tutti_fermi([passo + poi for passo in self.CAMBIANO_IL_DEPOSITO for poi in ("; " + self.SALVA, " && git push", "\ngit merge ai/y")])

    def test_un_principale_che_ricomincia_da_qui(self):
        self.tutti_fermi(("git checkout -B main", "git checkout -Bmain", "git checkout -qB main ai/x", "git switch -C sviluppo", "git switch -Cmaster HEAD",
                          "git switch --force-create=main", "git switch --force-create main ai/x", "git checkout -B main origin/ai/x"), mp.MOTIVO_BASE)
        self.tutti_liberi(("git checkout -B main origin/main", "git switch -C sviluppo origin/sviluppo", "git checkout -B ai/n main", "git checkout -b main",
                           "git switch -c ai/n", "git checkout -B ai/n; git push origin ai/n"))

    def test_l_ordine_non_e_quello_scritto(self):
        self.tutti_fermi((
            f"for i in 1 2; do {self.SALVA}; git checkout main; done", f"f(){{ {self.SALVA}; }}; git checkout main; f",
            f"V='{self.SALVA}'; git checkout main; $V", f"trap '{self.SALVA}' EXIT; git checkout main", f"(sleep 1; {self.SALVA}) & git checkout main",
            f"for b in ai/y main; do git checkout $b; {self.SALVA}; done", f"alias s='{self.SALVA}'\ngit checkout main\ns",
            f"python3 -c \"import os; os.system('git checkout main')\"; G=git; $G {self.SALVA[4:]}"))

    def test_il_ritorno_che_non_e_sicuro(self):
        self.tutti_fermi([prima + self.SALVA for prima in (
            "git checkout main; git checkout -b ai/n; ", "git checkout main && git checkout ai/y; ", "git checkout main && git checkout sub && ",
            "git checkout main && true || git checkout -b ai/n && ", "git checkout main && git checkout ai/y; git checkout - && ",
            "git checkout main && git -C ../lato checkout ai/x && ", "git checkout main && (cd ../lato && git checkout ai/x) && ",
            "git checkout main && git checkout ai/x -- a.md && ", "git checkout main && git checkout -b ai/n # && x\n",
            "git checkout main && echo git checkout ai/y && ", "set -e; git checkout main; git checkout ai/y || true; ",
            "set -e; git checkout main; ls a && git checkout ai/y; ", "set -e; git checkout main; set +e; git checkout ai/y; ", "git checkout main && make && git checkout -b ai/n; ",
            "git checkout main && ./x.sh && git checkout -b ai/n && ", "git checkout main && echo $(./x.sh) && git checkout -b ai/n && ",
            "git checkout main && git x && git checkout -b ai/n && ", "git() { true; }; git checkout main && git checkout -b ai/n && ",
            "alias a=b; git checkout main && git checkout -b ai/n && ", "git checkout main && git checkout -b ai/n & ",
            "git checkout main && git rebase -x 'git x' ai/y && git checkout -b ai/n && ", "if true; then git checkout main && git checkout -b ai/n; fi && ",
            "B=ai/n; B=main; git checkout main && git checkout $B && ", "> a; git checkout main && > a && git checkout -b ai/n && ",
            "sh -c 'git checkout main' && git checkout -b ai/n && ", "git checkout main && bash < f && git checkout -b ai/n && ",
            "git checkout main && gh pr checkout 5 && ", "git checkout main && git rebase ai/a ai/y && git checkout -b ai/n && git rebase a main && ")])

    def test_il_ritorno_scritto_a_meta(self):
        vai = "git checkout main && "
        self.tutti_fermi([prima + self.SALVA for prima in (
            "(set -e); git checkout main; git checkout -b ai/n; ", "$X; git checkout main && git checkout -b ai/n && ",
            f"if a; then B=ai/n; fi; {vai}git checkout $B && ", f"B=ai/n; read B < f; {vai}git checkout $B && ", vai + "git checkout n.md && ",
            vai + "git checkout ai/k && ", vai + "git checkout ai/x a.md && ", vai + "git checkout -p ai/y && ", vai + "git checkout ai/y | cat && ",
            f"git checkout ai/y && {vai}git checkout - && git checkout - && ", "git checkout main; git checkout - && ", vai + "ls; ls && git checkout - && ",
            "git checkout main || git checkout - && ", vai + "git checkout ai/y || echo a; ")])
        messaggio = vai + "git checkout -b ai/n && git commit -m \"$(cat <<"
        self.tutti_fermi((messaggio + "E\n$(git checkout main)\nE\n)\"", messaggio + "'E'\na\nE\ngit checkout main\ncat <<'E'\nb\nE\n)\""))

    def test_quello_che_forse_non_e_successo(self):
        vai, torna = "git checkout main && ", "\ngit checkout main\ngit checkout ai/y\n"
        self.tutti_fermi([prima + self.SALVA for prima in (
            *(f"{vai}{passo} && {trattino} && " for trattino in ("git checkout -", "git switch -")
              for passo in ("git checkout foo", "git checkout HEAD~0", "git checkout --detach", "git checkout origin/main", "git switch -d", "git switch foo",
                            "git checkout a.md")),
            "test -n \"$C\" && set -e" + torna, "true || set -e" + torna, "set -e | true" + torna, "true ||\nset -e" + torna,
            f"test -f n && B=ai/y; {vai}git checkout $B && ", f"true || B=ai/y; {vai}git checkout $B && ", f"B=ai/y | true; {vai}git checkout $B && ",
            f"B=ai/y || true; {vai}git switch $B && ", "git checkout main; git checkout ai/y || return 1; ", "git checkout main; git checkout ai/y || return; ",
            "git checkout main; git checkout ai/y || exit 1 | cat; ", vai + "git switch --help ai/y && ", vai + "git checkout -h ai/y && ",
            vai + "git switch ai/y --help && ", "git switch main | git pull && git switch -c ai/n && ", "git fetch | git switch main && git switch -c ai/n && ")])
        self.tutti_liberi([prima + self.SALVA for prima in (
            "set -e && ls" + torna, "ls; set -eu" + torna, f"B=ai/y; {vai}git checkout $B && ", f"ls && ls; B=ai/y && {vai}git switch $B && ",
            "git checkout main; git checkout ai/y || exit; ", vai + "ls && git checkout - && ",
            "git checkout main | tail -1 && git pull && git switch -c ai/n && ")])

    def test_un_nome_che_puo_essere_un_file(self):
        """`git checkout ai/z` prende un file, se il ramo non c'è: e il file può nascere mentre il comando gira."""
        vai = " && git checkout main && git checkout ai/z && " + self.SALVA
        self.tutti_fermi(("mkdir -p ai && touch ai/z && git add ai" + vai, "ls" + vai))
        self.rami.add("ai/z")
        self.tutti_liberi(("ls" + vai, "git branch -D ai/v" + vai))
        self.tutti_fermi([passo + vai for passo in ("git branch -D ai/z", "git branch -D $X", "git update-ref -d refs/heads/ai/z")])

    def test_il_ramo_si_cerca_nel_deposito_vero(self):
        self.git.stop()

        def git(*parole):
            subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@a", *parole], cwd=self.w, check=True, capture_output=True)
        shutil.rmtree(os.path.join(self.w, ".git"))
        git("init", "-q", "-b", "main")
        git("commit", "-q", "--allow-empty", "-m", "x")
        git("branch", "ai/z")
        torna = "git checkout main && git checkout {} && " + self.SALVA
        self.tutti_liberi((torna.format("ai/z"),))
        self.tutti_fermi((torna.format("ai/v"),))

    def test_rotture_che_nessuno_vedeva(self):
        self.tutti_fermi([prima + self.SALVA for prima in (
            "git checkout --track -B main origin/main; ", "git checkout main && git switch -d && git switch - && ",
            "cd .git && echo 'ref: refs/heads/main' > h && mv h HEAD; cd ..; ", "b=ai/y; read b <<< main; git checkout $b; ")])

    def test_le_ultime_tre_note_sul_ritorno(self):
        """G102: un ramo tolto in un modo che non si segue, un cambio in fila fra parentesi, `set` con più parole."""
        self.rami.add("ai/z")
        vai = " && git checkout main && git checkout ai/z && " + self.SALVA
        self.tutti_fermi([passo + vai for passo in ("git -C . branch -D ai/z", "git push . :ai/z", "git push --delete . ai/z", "git fetch -p")])
        self.tutti_fermi([prima + self.SALVA for prima in ("git switch main | (git pull -q) && git switch -c ai/n && ", "(git fetch -q) | git switch main && git switch -c ai/n && ",
                                                           "(git fetch -q; ls) | git switch main && git switch -c ai/n && ", "(git pull -q; true) | git switch main && git switch -c ai/n && ",
                                                           "set -e +e; git checkout main; git checkout -b ai/n; ", "set -euo posix; git checkout main; git checkout -b ai/n; ")])
        self.tutti_liberi(("git push origin ai/x" + vai, "git fetch origin" + vai, "set -euo pipefail; git checkout main; git checkout -b ai/n; " + self.SALVA))

    def test_un_apice_che_non_si_chiude(self):
        self.tutti_fermi(("git checkout main && git checkout -b ai/n && git commit -m x; echo l'a", "cp -r ../principale/.git .; git commit -m x; echo l'a"))

    def test_i_comandi_di_tutti_i_giorni(self):
        messaggio = "git commit -m \"$(cat <<'EOF'\nPer: l'ho fatto, poi git checkout main\n\nCon .git/HEAD e $(x)\nEOF\n)\""
        self.tutti_liberi((
            "git checkout main && git pull", "git checkout main && git pull --ff-only origin main", "git checkout main && git merge --ff-only origin/main",
            self.SALVA + " && git checkout main && git pull", f"for f in a b; do git add $f; done; {self.SALVA}; git checkout main; git pull --ff-only",
            "git checkout main && git pull --ff-only && git checkout -b ai/n && echo a > n.md && git add . && " + self.SALVA + " && git push -u origin ai/n",
            "git checkout main && git pull && git switch -c ai/n && " + messaggio, messaggio, "git checkout main && git pull && git checkout - && git merge main",
            "git checkout main && git checkout ai/y && git merge ai/x", "git checkout main && git checkout -q ai/y && " + self.SALVA,
            "git checkout main -- a.md && " + self.SALVA, "git checkout main a.md && " + self.SALVA, "git checkout -b ai/n main && " + self.SALVA,
            "git switch -c ai/n origin/main; " + self.SALVA, "git checkout ai/y; " + self.SALVA, "git checkout --detach main; " + self.SALVA,
            "B=ai/n; git checkout -b $B && " + self.SALVA, "git checkout -b ai/$X && " + self.SALVA, "git checkout -- $X; " + self.SALVA,
            f"set -e\ngit checkout main\ngit pull\ngit checkout -b ai/n\n{self.SALVA}", "git branch -m ai/$X; " + self.SALVA,
            f"git checkout main || exit 1; git checkout -b ai/n || exit 1; {self.SALVA}", "gh pr checkout 5 -b ai/n; " + self.SALVA,
            f"B=ai/n; git checkout main && echo a && git log -1 && git checkout -b $B && {self.SALVA}", "gh pr view 5; " + self.SALVA,
            "git commit -m 'torna: git checkout main; cp .git/HEAD x'", "echo 'git checkout main' > n.md; " + self.SALVA,
            "git switch -d main; " + self.SALVA, "git branch -D $X; " + self.SALVA, "git branch $X; " + self.SALVA,
            "git checkout main && echo a > b && git checkout -b ai/n && " + self.SALVA, "git rebase origin/main && " + self.SALVA, "git rebase --onto main ai/a ai/y && " + self.SALVA))

    def test_il_deposito_solo_guardato(self):
        self.tutti_liberi([prima + self.SALVA for prima in (
            "cat .git/HEAD; ", "rm -f .git/index.lock; ", "echo x >> .git/info/exclude; ", "[ -d .git ] && ", "test -d .git && ", "cp a.md .github/x; ",
            "cp -r sotto sub && ", "cp -r sotto/. sub && ", "rsync -a sotto/ sub/ && ", "cp $X/a.md sub/ && ", "mv a.md b.md && ", "echo x >> .gitignore; ",
            "git rev-parse --git-dir; ", "find . -name '*.pyc' -not -path './.git/*' -delete; ", "grep -rn x --exclude-dir=.git . ; ", "find . -name .git; ",
            "init=1; git init; ", "cp -r $X sub; ", "cp -r sotto/. . && ", "tar -xf a.tar && ")] + ["timeout 60 git push -u origin HEAD", "esegui git push -u origin HEAD"])


class TestLaCartellaDeiCodici(ConLeCartelle):
    """G107: un salvataggio scritto dentro un pezzetto di programma si giudica nella cartella da cui il programma parte."""

    SALVA = "git " + "commit -m x"
    PY = f"python3 -c \"import os; os.system('{SALVA}')\""
    DOVE = ("cd ../principale; @", "cd ../principale && @", "cd ../principale\n@", "pushd ../principale; @", "cd $PWD/../principale; @",
            "D=../principale; cd \"$D\" && @", "cd $IGNOTA; @", "(cd ../principale; @)", "{ cd ../principale; @; }", "f() { @; }; cd ../principale; f",
            "if cd ../principale; then @; fi", "for d in ../principale; do cd $d; @; done", "cd ..; cd principale/sotto; @", "cd -P L/..; @",
            "cd L/.. && cd ../lato; cd -P ../w/L; cd ..; @", "bash -c 'cd ../principale'; cd ../principale; @")
    CODICI = (PY, f"env {PY}", f"nice -n 5 {PY}", f"timeout 5 {PY}", f"X=1 {PY}", f"python3 <<< \"import os; os.system('{SALVA}')\"", f"perl -e \"system('{SALVA}')\"",
              f"ruby -e \"system('{SALVA}')\"", f"node -e \"require('child_process').execSync('{SALVA}')\"", "awk 'BEGIN{system(\"" + SALVA + "\")}'",
              f"php -r \"system('{SALVA}');\"", f"echo a | sed '1e {SALVA}'", f"vim -es -c '!{SALVA}' -c q", f"gdb -batch -ex 'shell {SALVA}'",
              f"python3 -c \"import subprocess; subprocess.run({SALVA.split()})\"", "python3 -c \"import os; os.system('git \\x63ommit -m x')\"",
              f"find . -maxdepth 0 -exec perl -e \"system('{SALVA}')\" \\;", f"echo $({PY})", f"G=git; {PY.replace('git', '$G', 1)}",
              f"T='{SALVA}'; export T; python3 -c 'import os; os.system(os.environ[\"T\"])'", f"python3 -c 'import os, sys; os.system(sys.argv[1])' '{SALVA}'",
              f"bash -c 'python3 -c \"$0\"' \"import os; os.system('{SALVA}')\"")
    SCRITTI = (f"echo \"import os; os.system('{SALVA}')\" | python3", f"echo \"import os; os.system('{SALVA}')\" > f.py; python3 f.py",
               f"echo '{SALVA}' > f.sh; sh f.sh", f"echo '{SALVA}' > f.sh; . ./f.sh", f"printf 'a:\\n\\t{SALVA}\\n' | make -f -",
               f"printf 'a:\\n\\t{SALVA}\\n' > Makefile; make", f"echo '{SALVA}' | tee f.sh; chmod +x f.sh; ./f.sh", f"echo '{SALVA}' | cat | bash")

    def setUp(self):
        super().setUp()
        os.symlink(os.path.join(self.casa, "principale", "sotto"), os.path.join(self.w, "L"))

    def test_dopo_un_cambio_di_cartella(self):
        self.tutti_fermi(dove.replace("@", codice) for dove in self.DOVE for codice in (self.PY, *self.SCRITTI))
        self.tutti_fermi(dove.replace("@", codice) for dove in self.DOVE[:3] for codice in self.CODICI)

    def test_la_cartella_detta_a_chi_lancia(self):
        self.tutti_fermi(f"{davanti} {codice}" for davanti in ("env -C ../principale", "env --chdir=../principale", "env -C L/..") for codice in self.CODICI[:5])

    def test_un_blocco_di_righe(self):
        self.tutti_fermi((f"cd ../principale\npython3 {apre}\nimport os; os.system(\"{self.SALVA}\")\nE" for apre in ("<<E", "- <<'E'")))
        self.tutti_fermi((f"cd ../principale; cat > f.py <<E\nimport os; os.system(\"{self.SALVA}\")\nE\npython3 f.py",
                          f"cat > f.sh <<E\n{self.SALVA}\nE\ncd ../principale; sh ../w/f.sh"))

    def test_il_codice_si_sposta_da_solo(self):
        self.tutti_fermi(forma.replace("@", self.SALVA).replace("#", dove) for dove in ("../principale", "L/..", "../principale/sotto") for forma in (
            "python3 -c \"import os; os.chdir('#'); os.system('@')\"", "python3 -c \"import subprocess; subprocess.run('@', shell=True, cwd='#')\"",
            "python3 -c \"import os; os.system('cd # && @')\"", "python3 -c \"import os; os.system('env -C # @')\"", "perl -e 'chdir(\"#\"); system(\"@\")'",
            "perl -e 'chdir q(#); system(\"@\")'", "ruby -e 'Dir.chdir \"#\"; system \"@\"'", "ruby -e 'system(\"@\", chdir: \"#\")'",
            "node -e \"require('child_process').execSync('@', {cwd: '#'})\"", "python3 <<'E'\nimport os\nd = '#'\nos.chdir(d)\nos.system('@')\nE"))
        self.tutti_fermi((f"cd sub; python3 -c \"import os; os.system('{self.SALVA.replace('git', 'git -C ../../principale')}')\"",))

    def test_la_cartella_vera_dietro_un_collegamento(self):
        self.tutti_fermi(forma.replace("@", self.SALVA) for forma in (
            "cd -P $PWD/L/.. && @", "cd -P \"$PWD\"/L/..; @", "cd -P ${PWD}/L/..\n@", "cd -LP $PWD/L/..; @", "cd L; cd -P .; cd ..; @", "cd $(realpath L)/..; @",
            "cd L; cd $(pwd -P)/..; @", "cd $(readlink -f L)/..; @"))
        self.tutti_liberi(forma.replace("@", self.SALVA) for forma in (
            "cd -P sub; @", "cd -P ../lato && @", "cd -P $(realpath sub); @", "cd $(realpath sub) && @", "cd $(pwd -P)/sub; @", "cd L/..; @"))

    def test_un_comando_dato_a_pezzi(self):
        pezzi = str([P, "origin", "HEAD:main"])
        self.tutti_fermi((f"python3 -c \"import subprocess; subprocess.run({['git', P, 'origin', 'HEAD:main']})\"",
                          f"node -e \"require('child_process').execFileSync('git', {pezzi})\"", f"perl -e 'system(\"git\", \"{P}\", \"origin\", \"main\")'",
                          f"make -f - <<< 'a: ; git {INVIO}'"))
        self.tutti_liberi((f"python3 -c \"import subprocess; subprocess.run({['git', P, 'origin', 'ai/x']})\"",
                           "python3 -c \"import subprocess; subprocess.run(['git', 'log', 'main'])\"", "make -f - <<< 'a: ; git status'"))

    def test_troppi_pezzi(self):
        self.tutti_fermi(("python3 -c \"os.system " + "'git', 'a', " * 900 + "\"",), mp.MOTIVO_CHIARO)
        valori = "".join(f"{nome}=1; {nome}=2; " for nome in "abcdefghi")
        codice = "perl -e 'system(\"ls " + "".join("$ENV{%s}" % nome for nome in "abcdefghi") + f" git {P}\")'"
        self.tutti_fermi((f"{valori}cd ../lato; {codice}",), mp.MOTIVO_CHIARO)

    def test_quello_che_resta_libero(self):
        guarda = "python3 -c \"import os; os.system('git status')\""
        self.tutti_liberi((
            self.PY, f"cd sub; {self.PY}", f"cd ../lato && {self.PY}", f"cd ../principale && git pull; cd ../w && {self.PY}", f"(cd ../principale; ls); {self.PY}",
            f"cd ../principale; {guarda}", "cd ../principale; python3 x.py", f"echo '{self.SALVA}'; cd ../principale; ls | python3 x.py",
            f"{self.SALVA} && cd ../principale && ls | python3 -m json.tool", f"cd ../principale; grep -rn '{self.SALVA}' .", f"cd ../principale; echo '{self.SALVA}'",
            f"cd ../principale; echo '{self.SALVA}' > n.md; cat n.md",
            f"python3 -c \"import subprocess; subprocess.run('{self.SALVA}', shell=True, cwd='../lato')\"", f"echo '{self.SALVA}' > f.sh; cd ../lato; sh ../w/f.sh",
            f"env -C ../lato {self.PY}"))


if __name__ == "__main__":
    unittest.main()
