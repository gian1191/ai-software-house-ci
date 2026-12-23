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


if __name__ == "__main__":
    unittest.main()
