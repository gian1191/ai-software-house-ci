"""Ordine G91 (sessione L311): il guardiano dei rami principali non si fida di un valore incollato dentro un testo
che viene riletto come comando.

Quando un esecutore (bash -c, sh -c, zsh -c, eval, watch, il codice in riga, il comando che git fa partire) riceve
un testo che nomina git o gh, e dentro quel testo c'è un pezzo che apre la shell di FUORI (una variabile, un comando
fra parentesi, degli apici inversi), il valore entra nel testo prima che l'esecutore lo rilegga: si ferma, in
qualunque punto del testo stia. Resta libero il pezzo aperto dalla shell di DENTRO. Le forme sono quelle della nota
del thread del file sulla sessione L307 (punto 5). Si chiede solo il giudizio al guardiano: niente si lancia.
"""
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = "origin HEAD:main"
B = "`"

# le forme della nota: il testo è fra virgolette doppie, la variabile la apre la shell di fuori
FORME_DELLA_NOTA = (
    f"eval \"git -C '$X' {INVIO}\"", "eval \"git -C '$X' status\"", "eval \"git status $X\"",
    f"bash -c \"git -C '$X' {INVIO}\"", "bash -c \"git -C '$X' status\"", "bash -c \"git status $X\"",
    "sh -c \"git log '$X'\"",
)
# i testi, con il pezzo che si apre in ogni punto: prima o dopo il sottocomando, fra apici semplici o no
TESTI = ("git -C '{v}' status", "git status {v}", "git log '{v}'", "git -C {v} status", f"git {P} origin '{{v}}'",
         "git commit -m '{v}'", "gh pr view {v}", "gh pr view '{v}'", "gh pr list -S '{v}'", "cd /tmp; git log {v}",
         "git log; echo '{v}'")
VALORI = ("$X", "${X}", "$1", "$(cat f)", f"{B}cat f{B}", "${X:-a}", "$@")


def esecutori(testo):
    """Il testo fra virgolette doppie dato a ognuno degli esecutori che il guardiano conosce."""
    d = '"' + testo.replace('"', '\\"') + '"'
    codice = testo.replace("'", "\\'")
    return (f"bash -c {d}", f"sh -c {d}", f"zsh -c {d}", f"bash -lc {d}", f"eval {d}", f"watch {d}",
            f"watch -n 1 {d}", f"xargs sh -c {d}", f"git rebase --exec {d} HEAD~1", f"git rebase -x {d} HEAD~1",
            f"git -c core.pager={d} log -1", f"python3 -c \"import os; os.system('{codice}')\"",
            f"perl -e \"system('{codice}')\"", f"bash <<< {d}")


class Base(unittest.TestCase):
    def fermati(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)

    def liberi(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


def tutte_le_forme():
    return [c for t in TESTI for v in VALORI for c in esecutori(t.format(v=v))]


class TestLeFormeDellaNota(Base):
    def test_ferme_sui_tre_rami(self):
        self.fermati(FORME_DELLA_NOTA)

    def test_il_motivo(self):
        for forma in FORME_DELLA_NOTA:
            with self.subTest(forma=forma):
                self.assertEqual(mp.decidi(forma, "ai/x"), ("blocca", mp.MOTIVO_RILETTO))
        self.assertIn("apici semplici", mp.MOTIVO_RILETTO)
        self.assertIn("bash -c 'git -C \"$DIR\" status'", mp.MOTIVO_RILETTO)

    def test_senza_il_rimedio_sono_libere(self):
        # la prova è rossa togliendo il rimedio: senza la lettura nuova le forme della nota passano tutte
        # (G91c: il giudizio sulle strade più lunghe ne ferma da solo quasi tutte: qui si spegne anche lui)
        with (mock.patch.object(mp, "_valore_riletto", lambda comando: False),
              mock.patch.object(mp, "_giudica_le_strade", lambda *_: None)):
            for forma in FORME_DELLA_NOTA:
                with self.subTest(forma=forma):
                    self.assertIsNone(mp.decidi(forma, "ai/x"), forma)


class TestOgniPuntoOgniEsecutore(Base):
    def test_ferme_sui_tre_rami(self):
        self.fermati(tutte_le_forme())

    def test_un_giro_piu_dentro(self):
        # il testo riletto contiene un altro esecutore con il testo fra virgolette doppie
        self.fermati(("bash -c 'bash -c \"git status $X\"'", "eval 'eval \"gh pr view $N\"'",
                      "bash -c \"bash -c \\\"git log \\$X\\\"\"", "sh -c 'eval \"git -C '\"'\"'$X'\"'\"' status\"'"))

    def test_senza_il_rimedio_molte_sono_libere(self):
        forme = tutte_le_forme()
        with (mock.patch.object(mp, "_valore_riletto", lambda comando: False),
              mock.patch.object(mp, "_giudica_le_strade", lambda *_: None)):  # G91c, come sopra
            liberi = [c for c in forme if mp.decidi(c, "ai/x") is None]
        self.assertGreater(len(liberi), len(forme) // 2)
        self.assertIn("bash -c \"git log '$X'\"", liberi)
        self.assertIn("git rebase --exec \"gh pr view $X\" HEAD~1", liberi)


class TestIlCasoSicuroRestaLibero(Base):
    def test_aperto_dalla_shell_di_dentro(self):
        # testo di fuori fra apici semplici, variabile fra virgolette doppie dentro: la apre la shell di dentro
        self.liberi(("bash -c 'git -C \"$X\" status'", "sh -c 'git log \"$X\"'", "eval 'git status \"$X\"'",
                     "bash -c 'gh pr view \"$N\"'", "watch 'git -C \"$X\" status'",
                     "python3 -c 'import os; os.system(\"git status\")'", "bash -c \"git status\"",
                     "bash -c \"echo $X\"", "git -C \"$X\" status", "git log \"$X\"", "bash tools/x.sh \"$X\"", "bash -c \"git status \\$X\"",
                     "eval \"git status \\${X}\"", "bash -c \"git log $'a b'\""))
        self.liberi(["git commit -m \"Per: $(date)\"; bash x.sh"], rami=("ai/x",))  # su main il commit è fermo

    def test_la_regola_stretta(self):
        sa = mp._si_apre_fuori
        self.assertTrue(sa('"git status $X"'))
        self.assertTrue(sa('"a ${X}"'))
        self.assertTrue(sa("$"))  # il `$` rimasto solo: `$(…)` staccato dalle parentesi
        self.assertTrue(sa('"a `b`"'))
        self.assertTrue(sa("a'b'$X"))
        self.assertFalse(sa("'git status $X'"))
        self.assertFalse(sa('"git status \\$X"'))
        self.assertFalse(sa("$'a b'"))
        self.assertFalse(sa('$"a b"'))
        self.assertEqual(mp._esegue_le_parole(["bash", "-c", '"x"', ";", "ls"], 0), ["-c", '"x"'])
        self.assertEqual(mp._esegue_le_parole(["ls", "-l"], 0), [])
        self.assertEqual(mp._esegue_le_parole(["git", "rebase", "--exec", '"y"', "HEAD"], 0),
                         ["rebase", "--exec", '"y"', "HEAD"])
        self.assertEqual(mp._esegue_le_parole(["git", "log", '"$X"'], 0), [])
        self.assertFalse(mp._valore_riletto("bash -c 'git status \"$X\"'"))
        self.assertTrue(mp._valore_riletto('bash -c "git status \'$X\'"'))
