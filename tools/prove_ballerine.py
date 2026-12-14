"""Prove ballerine: le prove che possono diventare rosse per caso, senza un errore vero nel codice.

Cerca tre segni nei file della cartella delle prove (ordini C13 e C39). I file si leggono con `ast`,
cioè come li legge Python: commenti, spiegazioni e testi tra virgolette non contano.
  - attesa lunga: `sleep` (di `time` o di `asyncio`) con più di 2 secondi, scritti come numero
    o come nome di una costante del file con quel numero;
  - orologio vero: `datetime.now()`, `datetime.utcnow()`, `datetime.today()`, `date.today()` in una prova
    che non mette un orologio finto (conta la prova, cioè la funzione o la classe, non tutto il file);
  - righe contate: `exec(compile(` con righe vuote davanti, cioè la prova esegue un pezzo del sorgente
    contandone le righe (si rompe appena qualcuno sposta una riga, e può cambiare con la versione di Python).

Sono sospette, non per forza sbagliate: ogni file dell'elenco va guardato con il suo ordine.
I file guardati a mano e giudicati sicuri si scrivono in `ECCEZIONI` (file, motivo).
Uso: python -m tools.prove_ballerine   (dalla radice del progetto; scrive docs/architettura/prove-ballerine.md)
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ATTESA = "attesa lunga: sleep con più di 2 secondi"
OROLOGIO = "orologio vero: data o ora di oggi senza orologio finto"
RIGHE = "righe contate: exec(compile( con righe vuote davanti"

SECONDI_MASSIMI = 2
USCITA = Path("docs/architettura/prove-ballerine.md")

# File guardati a mano e giudicati sicuri: (percorso dalla radice, motivo). Vuoto alla nascita.
ECCEZIONI: tuple[tuple[str, str], ...] = (
    # K54: le prove vere del recinto aspettano in un posto solo (non_compare) e diventano rosse subito.
    ("tests/test_recinto.py", "attesa necessaria: si controlla che una cosa non succeda"),
)

_ADESSO = {"now", "today", "utcnow"}
_NOMI_DATA = {"datetime", "date"}
_OROLOGIO_FINTO = re.compile(r"freeze_?time|freezegun|time_machine")
_TESTO_OROLOGIO = re.compile(r"datetime|\.now\b|\.today\b|utcnow|time\.time|monotonic|^(?:now|today|time|date)$")
_FUNZIONI = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Sospetta:
    file: str  # percorso dalla radice del progetto, es. tests/test_x.py
    riga: int
    motivo: str


def _nome_chiamata(nodo: ast.Call) -> tuple[str, ...]:
    """Il nome puntato della funzione chiamata: `a.b.c()` -> ('a', 'b', 'c'). Vuoto se non è un nome."""
    pezzi: list[str] = []
    f = nodo.func
    while isinstance(f, ast.Attribute):
        pezzi.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        pezzi.append(f.id)
        return tuple(reversed(pezzi))
    return ()


def _costanti_numeriche(albero: ast.Module) -> dict[str, float]:
    """Le costanti del file scritte come `NOME = numero`. Un nome riassegnato con valori diversi vale il maggiore."""
    costanti: dict[str, float] = {}
    for nodo in albero.body:
        if isinstance(nodo, ast.Assign) and isinstance(nodo.value, ast.Constant) \
                and isinstance(nodo.value.value, (int, float)) and not isinstance(nodo.value.value, bool):
            for bersaglio in nodo.targets:
                if isinstance(bersaglio, ast.Name):
                    costanti[bersaglio.id] = max(costanti.get(bersaglio.id, 0), nodo.value.value)
    return costanti


def _secondi(nodo: ast.Call, costanti: dict[str, float]) -> float | None:
    argomento = nodo.args[0] if nodo.args else next((k.value for k in nodo.keywords if k.arg in ("secs", "delay")), None)
    if isinstance(argomento, ast.Constant) and isinstance(argomento.value, (int, float)):
        return argomento.value
    if isinstance(argomento, ast.Name):
        return costanti.get(argomento.id)
    return None


def _attesa_lunga(nodo: ast.Call, costanti: dict[str, float]) -> bool:
    nome = _nome_chiamata(nodo)
    if nome not in (("sleep",), ("time", "sleep"), ("asyncio", "sleep")):
        return False
    secondi = _secondi(nodo, costanti)
    return secondi is not None and secondi > SECONDI_MASSIMI


def _orologio_vero(nodo: ast.Call) -> bool:
    nome = _nome_chiamata(nodo)
    return len(nome) >= 2 and nome[-1] in _ADESSO and nome[-2] in _NOMI_DATA


def _inizia_con_a_capo(nodo, nomi_con_a_capo: set[str]) -> bool:
    while isinstance(nodo, ast.BinOp):
        nodo = nodo.left
    if isinstance(nodo, ast.JoinedStr) and nodo.values:
        nodo = nodo.values[0]
    if isinstance(nodo, ast.Name):
        return nodo.id in nomi_con_a_capo
    return isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and nodo.value.startswith("\n")


def _righe_contate(nodo: ast.Call, nomi_con_a_capo: set[str]) -> bool:
    """`compile(<testo che comincia con a capo>, ...)`, cioè il codice finisce poi in `exec`."""
    return _nome_chiamata(nodo) == ("compile",) and bool(nodo.args) and _inizia_con_a_capo(nodo.args[0], nomi_con_a_capo)


def _orologio_finto_in(nodi) -> bool:
    """Vero se uno dei nodi contiene un orologio finto: freezegun o un `patch` che prende di mira l'orologio.

    Conta il bersaglio del patch (i testi passati in posizione), non i valori di `side_effect=` e simili."""
    for radice in nodi:
        for n in ast.walk(radice):
            if isinstance(n, ast.Name) and _OROLOGIO_FINTO.search(n.id):
                return True
            if isinstance(n, ast.Attribute) and _OROLOGIO_FINTO.search(n.attr):
                return True
            if isinstance(n, ast.Call):
                nome = _nome_chiamata(n)
                if nome and (nome[-1] == "patch" or (len(nome) >= 2 and nome[-2] == "patch")):
                    for a in n.args[:2]:
                        if isinstance(a, ast.Constant) and isinstance(a.value, str) and _TESTO_OROLOGIO.search(a.value):
                            return True
    return False


def _nodi_del_riparo(antenato: ast.AST) -> list[ast.AST]:
    """I pezzi di un antenato che valgono per tutte le prove che contiene."""
    if isinstance(antenato, _FUNZIONI):
        return [antenato]
    if isinstance(antenato, ast.ClassDef):
        comuni: list[ast.AST] = list(antenato.decorator_list)
        comuni += [n for n in antenato.body if not isinstance(n, (*_FUNZIONI, ast.ClassDef))]
        comuni += [n for n in antenato.body if isinstance(n, _FUNZIONI) and n.name in ("setUp", "setUpClass", "asyncSetUp")]
        return comuni
    # il resto è il file intero: contano solo le istruzioni fuori da funzioni e classi
    if not isinstance(antenato, ast.Module):
        return []
    return [n for n in antenato.body if not isinstance(n, (*_FUNZIONI, ast.ClassDef))]


def _nel_file(testo: str) -> list[tuple[int, str]]:
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return []
    costanti = _costanti_numeriche(albero)
    nomi_con_a_capo = {b.id for n in ast.walk(albero) if isinstance(n, ast.Assign)
                       and _inizia_con_a_capo(n.value, set()) for b in n.targets if isinstance(b, ast.Name)}
    con_exec = any(isinstance(n, ast.Call) and _nome_chiamata(n) == ("exec",) for n in ast.walk(albero))
    trovate: set[tuple[int, str]] = set()
    cache_riparo: dict[int, bool] = {}

    def riparo(antenati: list[ast.AST]) -> bool:
        for a in antenati:
            if id(a) not in cache_riparo:
                cache_riparo[id(a)] = _orologio_finto_in(_nodi_del_riparo(a))
            if cache_riparo[id(a)]:
                return True
        return False

    def visita(nodo: ast.AST, antenati: list[ast.AST]) -> None:
        if isinstance(nodo, ast.Call):
            if _attesa_lunga(nodo, costanti):
                trovate.add((nodo.lineno, ATTESA))
            if _orologio_vero(nodo) and not riparo(antenati):
                trovate.add((nodo.lineno, OROLOGIO))
            if con_exec and _righe_contate(nodo, nomi_con_a_capo):
                trovate.add((nodo.lineno, RIGHE))
        figli = antenati + [nodo] if isinstance(nodo, (*_FUNZIONI, ast.ClassDef, ast.Module)) else antenati
        for figlio in ast.iter_child_nodes(nodo):
            visita(figlio, figli)

    visita(albero, [])
    return sorted(trovate)


def sospette(cartella_tests) -> list[Sospetta]:
    """I punti sospetti di tutti i file .py della cartella delle prove, in ordine di file e di riga."""
    cartella = Path(cartella_tests)
    escluse = {file for file, _motivo in ECCEZIONI}
    trovate = []
    for file in sorted(cartella.rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        nome = file.relative_to(cartella.parent).as_posix()
        if nome in escluse:
            continue
        testo = file.read_text(encoding="utf-8", errors="replace")
        trovate += [Sospetta(nome, numero, motivo) for numero, motivo in _nel_file(testo)]
    return trovate


def elenco_md(trovate: list[Sospetta]) -> str:
    righe = [
        "# Prove ballerine",
        "",
        "Prove che possono diventare rosse per caso, senza un errore vero: aspettano molti secondi,",
        "usano il giorno e l'ora veri, oppure eseguono un pezzo del codice contandone le righe.",
        "Sono solo sospette: ogni file va guardato e, se serve, sistemato con un ordine a parte.",
        "",
        "Si rigenera con: `python -m tools.prove_ballerine` (dalla radice del progetto).",
        "",
    ]
    if not trovate:
        return "\n".join(righe + ["Nessuna prova sospetta.", ""])
    file = sorted({s.file for s in trovate})
    righe += [f"File sospetti: {len(file)}. Punti sospetti: {len(trovate)}.", "",
              "| File | Quanti punti | Perché è sospetta |", "| --- | --- | --- |"]
    # Senza i numeri di riga: aggiungere o togliere righe in un file non rende vecchio l'elenco (ordine C40).
    gruppi: dict[tuple[str, str], int] = {}
    for s in trovate:
        gruppi[(s.file, s.motivo)] = gruppi.get((s.file, s.motivo), 0) + 1
    righe += [f"| `{file}` | {quanti} | {motivo} |" for (file, motivo), quanti in gruppi.items()]
    return "\n".join(righe + [""])


def _uscita_dentro(radice, uscita) -> Path:
    """Il file di uscita, risolto; ValueError se la radice non ha `tests` o se l'uscita cade fuori dalla radice."""
    radice = Path(radice).resolve()
    if not (radice / "tests").is_dir():
        raise ValueError(f"in {radice} non c'è la cartella tests: indica la radice del progetto")
    pieno = Path(uscita).resolve()
    if not pieno.is_relative_to(radice):
        raise ValueError(f"l'elenco andrebbe in {pieno}, fuori dal progetto {radice}: non lo scrivo")
    return pieno


def testo_elenco(radice) -> str:
    """Il testo dell'elenco come lo scriverebbe oggi il programma, senza scriverlo."""
    return elenco_md(sospette(Path(radice) / "tests"))


def scrivi_elenco(cartella_tests, uscita) -> list[Sospetta]:
    """Scrive l'elenco in `uscita` (solo dentro la radice del progetto) e restituisce le sospette trovate."""
    cartella_tests = Path(cartella_tests)
    pieno = _uscita_dentro(cartella_tests.parent, uscita)
    trovate = sospette(cartella_tests)
    pieno.parent.mkdir(parents=True, exist_ok=True)
    pieno.write_text(elenco_md(trovate), encoding="utf-8")
    return trovate


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    radice = Path(argv[0] if argv else Path.cwd()).resolve()
    try:
        trovate = scrivi_elenco(radice / "tests", radice / USCITA)
    except ValueError as errore:
        print(f"prove_ballerine: {errore}", file=sys.stderr)
        return 2
    print(f"Prove sospette: {len({s.file for s in trovate})} file, {len(trovate)} punti. Elenco in {USCITA}.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
