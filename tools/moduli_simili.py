"""Moduli già esistenti simili a quelli che un ordine sta per creare: il modello li riusa, niente doppioni."""
import ast
import re
from pathlib import Path

PAROLE_VUOTE = {"con", "che", "per", "del", "della", "dalla", "dello", "nelle", "nella", "sono", "come",
                "solo", "dopo", "prima", "modulo", "pezzo", "ordine", "file", "test", "tools"}


def parole(testo: str) -> set[str]:
    """Parole utili (almeno 4 lettere, senza quelle generiche) di un testo o di un nome di file."""
    return {p for p in re.findall(r"[a-zà-ù]{4,}", testo.lower()) if p not in PAROLE_VUOTE}


def prima_riga_doc(percorso: Path) -> str:
    try:
        doc = ast.get_docstring(ast.parse(percorso.read_text(encoding="utf-8"))) or ""
    except (SyntaxError, OSError, UnicodeDecodeError):
        return ""
    return doc.strip().splitlines()[0][:120] if doc.strip() else ""


def simili(task: str, radice: Path, massimo: int = 5) -> list[tuple[str, str]]:
    """Coppie (nome modulo, prima riga della descrizione) dei moduli di tools/ con almeno 2 parole in comune."""
    cercate = parole(task)
    trovati: list[tuple[int, str, str]] = []
    for f in sorted((radice / "tools").glob("*.py")):
        if f.name.startswith("_"):
            continue
        comuni = len(cercate & parole(f.stem.replace("_", " ")))
        if comuni >= 2:
            trovati.append((comuni, f"tools.{f.stem}", prima_riga_doc(f)))
    trovati.sort(key=lambda t: (-t[0], t[1]))
    return [(nome, doc) for _, nome, doc in trovati[:massimo]]


def istruzione(task: str, radice: Path) -> str:
    """Testo da aggiungere all'istruzione del Developer; vuoto se non c'è niente di simile."""
    elenco = simili(task, radice)
    if not elenco:
        return ""
    righe = ["Esistono GIÀ moduli simili: riusali o estendili, NON crearne un altro con lo stesso scopo:"]
    righe += [f"- {nome}" + (f": {doc}" if doc else "") for nome, doc in elenco]
    return "\n".join(righe)
