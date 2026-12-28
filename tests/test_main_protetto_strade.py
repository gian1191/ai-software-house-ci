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
import sys
import unittest
from pathlib import Path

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
        for ricordi in (mp._blocchi_della_shell, mp._conti, mp._dove_finisce_prima):
            ricordi.cache_clear()


if __name__ == "__main__":
    unittest.main()
