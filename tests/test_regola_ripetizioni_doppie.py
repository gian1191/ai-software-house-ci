# prova-di-regola
"""K15: la forma più comune della segnalazione python:S8786 di Sonar, trovata in casa prima dell'unione.

La forma: in un'espressione regolare due ripetizioni senza fine, una dopo l'altra, che possono prendere lo stesso
carattere (anche con dei caratteri singoli in mezzo, se quel carattere va bene pure a loro). Esempio: `[^{}]*,[^{}]*`
(la virgola va bene a tutte e tre le parti). Su un testo lungo che non combacia, Python prova tutti i modi di dividerlo
fra le due ripetizioni: il tempo cresce col quadrato della lunghezza. È successo tre volte (13/12, 14/12, 21/12) che
una riga così entrasse in sviluppo e fermasse main per ore.

Guarda le espressioni scritte dentro `re.<funzione>("…")` in tutti i file Python del progetto. Quelle già presenti
prima di questa prova sono nell'elenco GIA_PRESENTI (Sonar non le ha segnalate): ogni espressione nuova con questa
forma fa rosso. Per correggerla: togli il carattere in comune da una delle due parti (come ha fatto l'ordine G90).
"""
import ast
import re
import subprocess
import unittest
from pathlib import Path

try:
    from re import _constants as C, _parser as P  # Python 3.11 e dopo
except ImportError:  # pragma: no cover - Python vecchio
    import sre_constants as C
    import sre_parse as P

CASA = Path(__file__).resolve().parent.parent
TUTTI = frozenset(range(0x80))  # per sapere se due parti si toccano bastano i caratteri ASCII
_CATEGORIE = {C.CATEGORY_DIGIT: r"\d", C.CATEGORY_NOT_DIGIT: r"\D", C.CATEGORY_SPACE: r"\s",
              C.CATEGORY_NOT_SPACE: r"\S", C.CATEGORY_WORD: r"\w", C.CATEGORY_NOT_WORD: r"\W"}
_RIPETIZIONI = tuple(getattr(C, nome) for nome in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT") if hasattr(C, nome))
_ALL_INDIETRO = (C.MAX_REPEAT, C.MIN_REPEAT)  # le ripetizioni possessive non tornano indietro: non sono un problema

# (file, espressione) già nel progetto quando è nata questa prova: non si toccano qui, non si aggiungono.
GIA_PRESENTI = {
    ("tests/test_workflow_mutazioni.py", r"^([ \t]*)permissions:(.*)\n((?:\1[ \t]+.*\n)*)"),
    ("tools/comandi_distruttivi_regola.py",
     r"""\b(?:bash|sh|zsh|dash)\s+(?:-[A-Za-z]+\s+)*?-[A-Za-z]*c[A-Za-z]*\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")"""
     r"""|\beval\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")"""),
    ("tools/hooks/cartella_condivisa.py",
     r"""([^\s;&|(){}<>'\"`]*)\{([^{}\s'\"]*,[^{}\s'\"]*|[^{}\s'\".]+\.\.[^{}\s'\".]+)\}([^\s;&|(){}<>'\"`]*)"""),
    ("tools/pubblico_giro.py", r"/Users/|/home/|~/|@\S+\.\S+|https?://"),
    ("tools/titoli_pubblici.py",
     r"/Users/|/home/|~/|@\S+\.\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b|\.ts\.net|\b[0-9a-f]{12,}\b|https?://"),
    ("tools/visual_office.py", r"^(?:FAILED\s+)?(\S+::\S+|\S+\.test\.\w+)"),
    ("tools/workspace.py",
     r"""^\s*(?:export\s+)?(?:async\s+)?function\s*\*?\s*[\w$]+|^\s*(?:export\s+)?class\s+[\w$]+|^\s*(?:const|let|var)"""
     r"""\s+[\w$]+\s*=\s*(?:async\s*)?(?:function|\([^)]*\)\s*=>|[\w$]+\s*=>)|^\s*def\s+\w+|^\s*class\s+\w+.*:|^#{1,4}"""
     r"""\s|<(?:section|main|nav|header|footer|dialog|template|script|style)\b[^>]*\bid=\"[^\"]+\"|^\s*/\*\s*=+"""),
}


def caratteri(op, av, flags: int):
    """I caratteri (ASCII) che una parte da un carattere solo può prendere; None se la parte non è da un carattere."""
    if op == C.LITERAL:
        return frozenset({av}) & TUTTI
    if op == C.NOT_LITERAL:
        return TUTTI - {av}
    if op == C.ANY:
        return TUTTI if flags & re.S else TUTTI - {10}
    if op != C.IN:
        return None
    negato, scelti = False, set()
    for o, a in av:
        if o == C.NEGATE:
            negato = True
        elif o == C.LITERAL:
            scelti.add(a)
        elif o == C.RANGE:
            scelti.update(range(a[0], min(a[1], 0x7F) + 1))
        elif o == C.CATEGORY and a in _CATEGORIE:
            scelti.update(c for c in TUTTI if re.match(_CATEGORIE[a], chr(c)))
        else:
            return None
    scelti &= TUTTI
    return frozenset(TUTTI - scelti if negato else scelti)


def senza_fine(op, av, flags: int):
    """I caratteri di una ripetizione senza fine di una parte da un carattere (`x*`, `[a-z]+`, `.*?`), o None."""
    if op in _ALL_INDIETRO and av[1] == C.MAXREPEAT and len(av[2]) == 1:
        return caratteri(*av[2][0], flags)
    return None


def doppie(sequenza, flags: int) -> int:
    """Quante volte compare la forma, anche dentro i gruppi e le alternative."""
    parti, trovate = list(sequenza), 0
    for i, (op, av) in enumerate(parti):
        if op == C.SUBPATTERN:
            trovate += doppie(av[-1], flags)
        elif op == C.BRANCH:
            trovate += sum(doppie(ramo, flags) for ramo in av[1])
        elif op in _RIPETIZIONI:
            trovate += doppie(av[2], flags)
        comuni = senza_fine(op, av, flags)
        for op2, av2 in parti[i + 1:] if comuni else ():
            seconda = senza_fine(op2, av2, flags)
            if seconda is not None:
                trovate += bool(comuni & seconda)
                break
            singola = caratteri(op2, av2, flags)
            if singola is None:
                break
            comuni = comuni & singola
            if not comuni:
                break
    return trovate


def ha_la_forma(espressione: str) -> bool:
    try:
        albero = P.parse(espressione)
    except (re.error, RecursionError, OverflowError):
        return False
    return doppie(albero, albero.state.flags) > 0


def espressioni(testo: str):
    """(riga, espressione) di ogni `re.<funzione>("…")` con l'espressione scritta per intero."""
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return
    for nodo in ast.walk(albero):
        if (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)
                and isinstance(nodo.func.value, ast.Name) and nodo.func.value.id == "re" and nodo.args
                and isinstance(nodo.args[0], ast.Constant) and isinstance(nodo.args[0].value, str)):
            yield nodo.lineno, nodo.args[0].value


def file_python(cartella: Path = CASA) -> list[str]:
    fatto = subprocess.run(["git", "-C", str(cartella), "ls-files", "-z", "--", "*.py"],
                           capture_output=True, text=True, check=False)
    if fatto.returncode == 0 and fatto.stdout:
        return sorted(filter(None, fatto.stdout.split("\0")))
    salta = ("work/", "runs/", ".venv/", "riferimenti/", "skills-sorgenti/")
    return sorted(str(p.relative_to(cartella)) for p in cartella.rglob("*.py")
                  if not str(p.relative_to(cartella)).startswith(salta))


def trovate_nel_progetto(cartella: Path = CASA) -> list[tuple[str, int, str]]:
    trovate = []
    for nome in file_python(cartella):
        try:
            testo = (cartella / nome).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        trovate += [(nome, riga, e) for riga, e in espressioni(testo) if ha_la_forma(e)]
    return trovate


class LaForma(unittest.TestCase):
    def test_le_righe_che_hanno_fermato_main_il_21_dicembre(self):
        for prima in (r"--message=.*|-[a-zA-Z]*m.+", r"--(?:delete|move|copy|force)|-[a-zA-Z]*[dDmMcCf][a-zA-Z]*",
                      r"-[a-zA-Z]*[is][a-zA-Z]*|--shell|--login", r"\{([^{}]*,[^{}]*)\}"):
            with self.subTest(prima):
                self.assertTrue(ha_la_forma(prima))

    def test_le_stesse_righe_corrette_da_g90_passano(self):
        for dopo in (r"--message=.*|-[a-ln-zA-Z]*m.+", r"--(?:delete|move|copy|force)|-[abeg-ln-zABE-LN-Z]*[dDmMcCf][a-zA-Z]*",
                     r"-[a-hj-rt-zA-Z]*[is][a-zA-Z]*|--shell|--login", r"\{([^{},]*,[^{}]*)\}",
                     r"\{[^{}.]*(?:\.[^{}.]+)*\.\.[^{}]*\}"):
            with self.subTest(dopo):
                self.assertFalse(ha_la_forma(dopo))

    def test_esempi_semplici(self):
        for si in (r"a*a*", r"\s*\s+x", r"\w+\d+", r"x.*y.*", r"(?:a|[0-9]+[0-9]+)", r"\S+\.\S+", r"[^,]*?\s+"):
            with self.subTest(si):
                self.assertTrue(ha_la_forma(si))
        for no in (r"\d+\.\d+", r"\s*\w+", r"a{1,5}a*", r"[a-z]*[A-Z]+", r"(?s)\d*\D*", r"\b\w+\b",
                   r"x(?:a*)y", r"[\d]+", "[", r"\p"):
            with self.subTest(no):
                self.assertFalse(ha_la_forma(no))

    def test_il_punto_con_s_prende_anche_l_a_capo(self):
        self.assertTrue(ha_la_forma("(?s)\n*.*"))
        self.assertFalse(ha_la_forma("\n*.*"))

    def test_solo_le_espressioni_dentro_re(self):
        testo = 'import re\nA = re.compile(r"a*a*")\nB = re.search(r"\\d+", x)\nC = altro(r"a*a*")\nD = re.compile(f"{x}*")\n'
        self.assertEqual(list(espressioni(testo)), [(2, "a*a*"), (3, r"\d+")])
        self.assertEqual(list(espressioni("def (")), [])


class NelProgetto(unittest.TestCase):
    def test_nessuna_espressione_nuova_con_due_ripetizioni_che_si_toccano(self):
        nuove = [f"{nome}:{riga} {e}" for nome, riga, e in trovate_nel_progetto() if (nome, e) not in GIA_PRESENTI]
        self.assertEqual(nuove, [], "espressioni con la forma di python:S8786 (due ripetizioni senza fine che possono "
                                    "prendere lo stesso carattere): togli il carattere in comune da una delle due parti")

    def test_l_elenco_delle_gia_presenti_non_ha_voci_morte(self):
        ancora = {(nome, e) for nome, _, e in trovate_nel_progetto()}
        self.assertEqual(GIA_PRESENTI - ancora, set(), "togli dall'elenco le espressioni che non ci sono più")


if __name__ == "__main__":
    unittest.main()
