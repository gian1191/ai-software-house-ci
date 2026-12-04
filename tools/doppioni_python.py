"""Toglie le funzioni definite due volte nello stesso livello (mypy «already defined»), tenendo l'ultima."""
from __future__ import annotations

import ast


def togli_doppioni(testo: str) -> tuple[str, list[str]]:
    """(testo corretto, nomi tolti). Se il file non si legge il testo resta identico."""
    try:
        albero = ast.parse(testo)
    except SyntaxError:
        return testo, []
    righe = testo.splitlines(keepends=True)
    da_togliere: list[tuple[int, int]] = []
    nomi: list[str] = []
    for nodo in ast.walk(albero):
        corpo = getattr(nodo, "body", None)
        if not isinstance(corpo, list):
            continue
        viste: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for voce in corpo:
            if isinstance(voce, (ast.FunctionDef, ast.AsyncFunctionDef)):
                prima = viste.get(voce.name)
                if prima is not None:
                    inizio = min([prima.lineno] + [d.lineno for d in getattr(prima, "decorator_list", [])])
                    da_togliere.append((inizio, prima.end_lineno or prima.lineno))
                    nomi.append(voce.name)
                viste[voce.name] = voce
    for inizio, fine in sorted(da_togliere, reverse=True):
        del righe[inizio - 1:fine]
    return ("".join(righe), nomi) if nomi else (testo, [])
