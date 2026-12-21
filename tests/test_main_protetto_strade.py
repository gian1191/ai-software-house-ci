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


if __name__ == "__main__":
    unittest.main()
