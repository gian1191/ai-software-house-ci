"""Sostituisce una funzione o classe Python indicata per nome, senza ricopiare il vecchio testo."""

from __future__ import annotations

import ast
import textwrap

_DEF = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _valido(testo: str) -> bool:
    try:
        ast.parse(testo)
    except (SyntaxError, ValueError):
        return False
    return True


def trova(testo: str, nome: str) -> tuple[int, int] | None:
    """Righe (inizio, fine) 0-based, fine esclusa, includendo i decoratori; «Classe.metodo» per i metodi."""
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return None
    corpo: list[ast.stmt] = albero.body
    nodo: ast.AST | None = None
    for parte in nome.split("."):
        nodo = next((n for n in corpo if isinstance(n, _DEF) and n.name == parte), None)
        if nodo is None:
            return None
        corpo = nodo.body  # type: ignore[attr-defined]
    if not isinstance(nodo, _DEF):
        return None
    inizio = min([nodo.lineno] + [d.lineno for d in nodo.decorator_list]) - 1
    return inizio, nodo.end_lineno or nodo.lineno


def sostituisci(testo: str, nome: str, nuovo: str) -> str | None:
    posto = trova(testo, nome)
    if posto is None:
        return None
    inizio, fine = posto
    righe = testo.split("\n")
    prima = righe[inizio]
    rientro = prima[:len(prima) - len(prima.lstrip())]
    blocco = textwrap.indent(textwrap.dedent(nuovo).strip("\n"), rientro).split("\n")
    risultato = "\n".join(righe[:inizio] + blocco + righe[fine:])
    return risultato if _valido(risultato) else None


def aggiungi_in_coda(testo: str, nuovo: str) -> str | None:
    base = testo.rstrip("\n")
    risultato = (base + "\n\n\n" if base else "") + textwrap.dedent(nuovo).strip("\n") + "\n"
    return risultato if _valido(risultato) else None


def applica(testo: str, nome: str, nuovo: str) -> str | None:
    if trova(testo, nome) is not None:
        return sostituisci(testo, nome, nuovo)
    return aggiungi_in_coda(testo, nuovo)
