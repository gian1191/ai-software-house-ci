"""Controllo «documentazione allineata»: dopo ogni unione in main elenca i moduli di tools/ che nessun documento cita.

Solo avviso: scrive l'elenco in runs/doc-non-allineata.txt (se serve) e finisce sempre con esito 0,
così non ferma mai l'unione. Uso: python -m tools.doc_allineata [radice]
Per riscrivere l'elenco dei moduli partendo dal codice: python -m tools.doc_allineata --scrivi [radice]"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

CARTELLE_CODICE = ("tools", "tools/hooks")
CARTELLE_DOCUMENTI = ("docs",)
DOCUMENTI_RADICE = ("README.md", "AGENTS.md", "CLAUDE.md")
FILE_FUORI = {"__init__.py", "comune.py"}


def moduli(radice: Path) -> list[str]:
    """I file .py di tools/ e tools/hooks/ come percorsi relativi, in ordine."""
    trovati = []
    for cartella in CARTELLE_CODICE:
        for f in sorted((radice / cartella).glob("*.py")):
            if f.name not in FILE_FUORI:
                trovati.append(f"{cartella}/{f.name}")
    return trovati


def testo_documenti(radice: Path) -> str:
    pezzi = []
    for cartella in CARTELLE_DOCUMENTI:
        for f in sorted((radice / cartella).rglob("*.md")):
            pezzi.append(f.read_text(encoding="utf-8", errors="replace"))
    for nome in DOCUMENTI_RADICE:
        f = radice / nome
        if f.is_file():
            pezzi.append(f.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(pezzi)


def non_citati(radice: Path) -> list[str]:
    """Moduli che nessun documento nomina (né col percorso né col nome del file)."""
    testo = testo_documenti(radice)
    return [m for m in moduli(radice) if m not in testo and Path(m).name not in testo]


PERCORSO = re.compile(r"`((?:tools|tests|docs|templates|skills|scripts|regole)/[A-Za-z0-9_./-]+\.[a-z]{1,4})`")


def riferimenti_rotti(radice: Path) -> list[str]:
    """Percorsi scritti nei documenti (come `tools/x.py`) che nel repo non esistono."""
    rotti = set()
    for cartella in CARTELLE_DOCUMENTI:
        for f in sorted((radice / cartella).rglob("*.md")):
            if f.name.startswith(("proposta-", "analisi-")):  # proposte e analisi datate: nominano anche file solo ipotizzati
                continue
            for percorso in PERCORSO.findall(f.read_text(encoding="utf-8", errors="replace")):
                if "<" not in percorso and not (radice / percorso).exists():
                    rotti.add(f"{percorso} (in {f.relative_to(radice)})")
    return sorted(rotti)


def controlla(radice: Path) -> str:
    """Testo dell'avviso, oppure stringa vuota se tutto è allineato."""
    mancano = non_citati(radice)
    rotti = riferimenti_rotti(radice)
    if not mancano and not rotti:
        return ""
    parti = []
    if mancano:
        parti.append("Documentazione non allineata: %d moduli senza una riga nei documenti:\n" % len(mancano)
                     + "\n".join("- " + m for m in mancano)
                     + "\nPer riscrivere l'elenco dal codice: python -m tools.doc_allineata --scrivi")
    if rotti:
        parti.append("I documenti nominano %d file che non esistono più:\n" % len(rotti) + "\n".join("- " + r for r in rotti))
    return "\n".join(parti)


ELENCO = "docs/architettura/08-elenco-moduli.md"
PAGINA_MODULI = "docs/architettura/03-moduli-tools.md"
INIZIO, FINE = "<!-- inizio:moduli-principali -->", "<!-- fine:moduli-principali -->"
MODULI_PRINCIPALI = ("workspace", "qa_tools", "load_guard", "stima_coda", "memory", "qa_verdetto", "research",
                     "router", "skills", "squad", "squad_pm", "test_rotti")


def _prima_riga(doc: str | None) -> str:
    righe = (doc or "").strip().splitlines()
    return righe[0].strip().replace("|", "/")[:140] if righe else ""


def usato_da(radice: Path, nome: str) -> list[str]:
    """File (orchestrator.py e tools/*.py) che importano il modulo."""
    trovati = []
    cerca = re.compile(rf"(?:from tools import .*\b{nome}\b|import tools\.{nome}\b|from tools\.{nome} import)")
    for f in [radice / "orchestrator.py", radice / "model_gateway.py", *sorted((radice / "tools").glob("*.py"))]:
        if f.is_file() and f.stem != nome and cerca.search(f.read_text(encoding="utf-8", errors="replace")):
            trovati.append(f.name)
    return trovati


def blocco_moduli_principali(radice: Path) -> str:
    """Per i moduli principali: scopo, funzioni pubbliche con la loro prima riga di descrizione, chi li importa."""
    pezzi = []
    for nome in MODULI_PRINCIPALI:
        f = radice / "tools" / f"{nome}.py"
        if not f.is_file():
            continue
        albero = ast.parse(f.read_text(encoding="utf-8"))
        pezzi += [f"### `tools/{nome}.py`", "", f"**Scopo**: {_prima_riga(ast.get_docstring(albero)) or '(manca la descrizione nel file)'}", ""]
        righe = []
        for n in albero.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_"):
                tipo = "classe" if isinstance(n, ast.ClassDef) else "funzione"
                righe.append(f"| `{n.name}` | {tipo} | {_prima_riga(ast.get_docstring(n))} |")
        if righe:
            pezzi += ["| Nome | Tipo | Cosa fa |", "|---|---|---|", *righe, ""]
        chi = usato_da(radice, nome)
        pezzi += ["**Importato da**: " + (", ".join(f"`{c}`" for c in chi) if chi else "nessun altro file"), ""]
    return "\n".join(pezzi)


def riscrivi_pagina_moduli(radice: Path) -> bool:
    """Rimette a posto il blocco dei moduli principali nella pagina 03 (solo se i segnaposto ci sono)."""
    pagina = radice / PAGINA_MODULI
    if not pagina.is_file():
        return False
    testo = pagina.read_text(encoding="utf-8")
    if INIZIO not in testo or FINE not in testo:
        return False
    testa, resto = testo.split(INIZIO, 1)
    coda = resto.split(FINE, 1)[1]
    pagina.write_text(testa + INIZIO + "\n\n" + blocco_moduli_principali(radice) + "\n" + FINE + coda, encoding="utf-8")
    return True


def scopo(file: Path) -> str:
    """Prima riga della docstring del modulo (lo scopo scritto da chi ha fatto il codice)."""
    try:
        doc = ast.get_docstring(ast.parse(file.read_text(encoding="utf-8")))
    except (SyntaxError, OSError):
        doc = None
    riga = (doc or "").strip().splitlines()[0] if doc and doc.strip() else "(manca la descrizione nel file)"
    return riga.replace("|", "/")


def testo_elenco(radice: Path) -> str:
    righe = ["# Elenco dei moduli di `tools/` e `tools/hooks/`", "",
             "> Pagina scritta dal codice: `python -m tools.doc_allineata --scrivi`. Non modificarla a mano:",
             "> lo scopo di ogni modulo è la prima riga della sua docstring.", "",
             "| Modulo | Scopo |", "|--------|-------|"]
    for m in moduli(radice):
        righe.append(f"| `{m}` | {scopo(radice / m)} |")
    return "\n".join(righe) + "\n"


RADICE_PROGETTO = Path(__file__).resolve().parent.parent


def main(argv: list[str], radice: Path = RADICE_PROGETTO) -> int:
    scrivi = "--scrivi" in argv
    altre = [a for a in argv[1:] if a != "--scrivi"]
    if altre:
        print("Uso: python -m tools.doc_allineata [--scrivi]")
        return 2
    if scrivi:
        (radice / ELENCO).parent.mkdir(parents=True, exist_ok=True)
        (radice / ELENCO).write_text(testo_elenco(radice), encoding="utf-8")
        print("Scritto " + ELENCO + (" e il blocco dei moduli principali in " + PAGINA_MODULI if riscrivi_pagina_moduli(radice) else ""))
        return 0
    avviso = controlla(radice)
    destinazione = radice / "runs" / "doc-non-allineata.txt"
    if avviso:
        print(avviso)
        try:
            destinazione.parent.mkdir(parents=True, exist_ok=True)
            destinazione.write_text(avviso + "\n", encoding="utf-8")
        except OSError:
            pass
    else:
        print("Documentazione allineata.")
        destinazione.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
