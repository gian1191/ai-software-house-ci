"""Ordine G90 (sessione L310): le cinque espressioni dei due guardiani segnalate da Sonar (python:S8786) sono
riscritte senza due ripetizioni accostate che prendono lo stesso carattere, e rispondono come prima.

Le vecchie sono copiate qui così come erano. La prova di uguaglianza le confronta con le nuove su TUTTE le parole
corte di un alfabeto piccolo scelto per ognuna (i segni che contano, una lettera che non conta), almeno diecimila
parole l'una, più i casi scritti a mano: stesse risposte con `fullmatch`, `match` e `search` (e, dove servono,
gli stessi pezzi trovati). La prova del tempo dà a ogni nuova un testo lungo fatto apposta: meno di un secondo.
La vecchia, su un testo dieci volte più corto, è già più lenta (dove il difetto si vede: con `fullmatch` la
vecchia del messaggio attaccato non perde tempo, ma Sonar la segnala lo stesso).
"""
import itertools
import re
import string
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

from tools.hooks import cartella_condivisa as cc  # noqa: E402

# nome: (espressione vecchia, opzioni, espressione nuova, alfabeto, lunghezza massima)
VECCHIE = {
    "graffe": (r"\{([^{}]*,[^{}]*)\}", 0, mp._GRAFFE, "{},a", 7),
    "sequenza": (r"\{[^{}]*\.\.[^{}]*\}", 0, mp._SEQUENZA, "{}.a,", 6),
    "messaggio_attaccato": (r"--message=.*|-[a-zA-Z]*m.+", re.S, cc._MESSAGGIO_ATTACCATO, "-ma=\nM", 6),
    "branch_cambia": (r"--(?:delete|move|copy|force)|-[a-zA-Z]*[dDmMcCf][a-zA-Z]*", 0, cc._BRANCH_CAMBIA,
                      "-dfFa1", 6),
    "sudo_shell": (r"-[a-zA-Z]*[is][a-zA-Z]*|--shell|--login", 0, cc._SUDO_SHELL, "-isSa1", 6),
}

A_MANO = [
    "", "{a,b}", "{a,b}{c,d}", "x{a,b,c}y", "{a{b,c}d}", "{,}", "{a,}", "{,a}", "{a..z}", "{1..9..2}", "{a.b}",
    "{a...b}", "{a.b..c}", "{..}", "{.,.}", "a}..{", "{a,b..c}", "{git,push}", "g{i,}t", "pu{sh,}",
    "-m", "-mx", "-am", "-amx", "-m=x", "--message", "--message=", "--message=ciao", "--message=a\nb", "-M",
    "-Mx", "-m\n", "-xm\n", "-1m", "--m", "-", "--",
    "-d", "-D", "-m", "-M", "-c", "-C", "-f", "-F", "-a", "-df", "-fd", "-xf", "-xF", "-v", "--delete", "--move",
    "--copy", "--force", "--delete=x", "--force-create", "--list", "-d1", "-1d", "--d",
    "-s", "-i", "-S", "-I", "-sE", "-Es", "-E", "-u", "--shell", "--login", "--login=x", "-is", "-s1", "--s",
]


def parole(alfabeto, lunghezza):
    for n in range(lunghezza + 1):
        for lettere in itertools.product(alfabeto, repeat=n):
            yield "".join(lettere)


def lettere_brevi():
    """Ogni lettera da sola, prima e dopo un'altra: tutte e 52, perché nell'alfabeto piccolo non ci stanno."""
    for c in string.ascii_letters:
        yield from ("-" + c, "-a" + c, "-" + c + "a", "-" + c + "1", "--" + c)


def risposta(espressione, testo, gruppo):
    risposte = []
    for metodo in (espressione.fullmatch, espressione.match, espressione.search):
        trovato = metodo(testo)
        risposte.append(None if trovato is None else (trovato.span(), trovato.group(1) if gruppo else None))
    return risposte


class UgualiAlleVecchieTest(unittest.TestCase):
    def test_zero_differenze_su_tutte_le_parole_corte(self):
        for nome, (vecchia, opzioni, nuova, alfabeto, lunghezza) in VECCHIE.items():
            with self.subTest(nome):
                vecchia = re.compile(vecchia, opzioni)
                self.assertEqual(nuova.flags, vecchia.flags)
                self.assertNotEqual(nuova.pattern, vecchia.pattern)
                gruppo = nome == "graffe"
                casi = list(parole(alfabeto, lunghezza))
                self.assertGreaterEqual(len(casi), 10_000)
                casi += A_MANO + list(lettere_brevi())
                diverse = [t for t in casi if risposta(vecchia, t, gruppo) != risposta(nuova, t, gruppo)]
                self.assertEqual(diverse, [])


class TempoTest(unittest.TestCase):
    # nome: (testo lungo fatto apposta, metodo usato dal guardiano, la vecchia è lenta su questo testo?)
    TESTI = {
        "graffe": (lambda n: "{" + "," * n, "search", True),
        "sequenza": (lambda n: "{" + "." * n, "search", True),
        "messaggio_attaccato": (lambda n: "-" + "m" * n, "fullmatch", False),
        "branch_cambia": (lambda n: "-" + "d" * n + "1", "fullmatch", True),
        "sudo_shell": (lambda n: "-" + "s" * n + "1", "fullmatch", True),
    }

    @staticmethod
    def misura(espressione, metodo, testo):
        inizio = time.perf_counter()
        getattr(espressione, metodo)(testo)
        return time.perf_counter() - inizio

    def test_un_testo_lungo_si_giudica_in_fretta(self):
        for nome, (testo, metodo, vecchia_lenta) in self.TESTI.items():
            with self.subTest(nome):
                vecchia, opzioni, nuova = VECCHIE[nome][:3]
                nuova_lungo = self.misura(nuova, metodo, testo(50_000))
                self.assertLess(nuova_lungo, 1.0)
                if vecchia_lenta:
                    vecchia_corto = self.misura(re.compile(vecchia, opzioni), metodo, testo(5_000))
                    self.assertGreater(vecchia_corto, nuova_lungo)


if __name__ == "__main__":
    unittest.main()
