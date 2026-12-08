"""Prove ballerine: le prove che possono diventare rosse per caso, senza un errore vero nel codice.

Cerca tre segni nei file della cartella delle prove (ordine C13):
  - attesa lunga: `time.sleep` con più di 2 secondi (la prova dipende da quanto è veloce il computer);
  - orologio vero: `datetime.now()` in un file che non mette mai un orologio finto (dipende dal giorno e dall'ora);
  - righe contate: `exec(compile(` con righe vuote davanti, cioè la prova esegue un pezzo del sorgente
    contandone le righe (si rompe appena qualcuno sposta una riga, e può cambiare con la versione di Python).

Sono sospette, non per forza sbagliate: ogni file dell'elenco va guardato con il suo ordine.
Uso: python -m tools.prove_ballerine   (dalla radice del progetto; scrive docs/architettura/prove-ballerine.md)
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

ATTESA = "attesa lunga: time.sleep con più di 2 secondi"
OROLOGIO = "orologio vero: datetime.now() senza orologio finto"
RIGHE = "righe contate: exec(compile( con righe vuote davanti"

SECONDI_MASSIMI = 2
USCITA = Path("docs/architettura/prove-ballerine.md")

_SONNO = re.compile(r"(?<![\w.])(?:time\.)?sleep\(\s*(\d+(?:\.\d*)?|\.\d+)\s*\)")
_ADESSO = re.compile(r"(?<![\w])(?:datetime\.)?datetime\.now\(")
_OROLOGIO_FINTO = re.compile(r"freeze_?time|freezegun"
                             r"|patch[\w.]*\([^\n]*[\"'][^\"'\n]*(?:datetime|\.now|time\.time|monotonic)")
_COMPILA_CON_A_CAPO = re.compile(r"""compile\(\s*["']\\n""")
_COMPILA_VARIABILE = re.compile(r"exec\(\s*compile\(\s*([A-Za-z_]\w*)\s*,")
_A_CAPO_IN_VARIABILE = r"(?m)^\s*{nome}\s*=\s*[\"']\\n"


@dataclass(frozen=True)
class Sospetta:
    file: str  # percorso dalla radice del progetto, es. tests/test_x.py
    riga: int
    motivo: str


def _righe_di_codice(testo: str):
    for numero, riga in enumerate(testo.splitlines(), 1):
        if not riga.lstrip().startswith("#"):
            yield numero, riga


def _nel_file(testo: str) -> list[tuple[int, str]]:
    trovate: list[tuple[int, str]] = []
    orologio_finto = bool(_OROLOGIO_FINTO.search(testo))
    con_exec = "exec(" in testo
    for numero, riga in _righe_di_codice(testo):
        if any(float(m.group(1)) > SECONDI_MASSIMI for m in _SONNO.finditer(riga)):
            trovate.append((numero, ATTESA))
        if not orologio_finto and _ADESSO.search(riga):
            trovate.append((numero, OROLOGIO))
        if con_exec and _righe_contate(testo, riga):
            trovate.append((numero, RIGHE))
    return trovate


def _righe_contate(testo: str, riga: str) -> bool:
    if _COMPILA_CON_A_CAPO.search(riga):
        return True
    m = _COMPILA_VARIABILE.search(riga)
    return bool(m and re.search(_A_CAPO_IN_VARIABILE.format(nome=re.escape(m.group(1))), testo))


def sospette(cartella_tests) -> list[Sospetta]:
    """I punti sospetti di tutti i file .py della cartella delle prove, in ordine di file e di riga."""
    cartella = Path(cartella_tests)
    trovate = []
    for file in sorted(cartella.rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        nome = file.relative_to(cartella.parent).as_posix()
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
              "| File | Riga | Perché è sospetta |", "| --- | --- | --- |"]
    righe += [f"| `{s.file}` | {s.riga} | {s.motivo} |" for s in trovate]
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
