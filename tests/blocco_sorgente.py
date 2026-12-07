"""Aiutante delle prove (non è una prova): trova un pezzo di un programma e lo rende eseguibile.

Alcune prove vogliono far girare da solo un pezzetto di un file, per esempio il blocco
`if __name__ == "__main__":` in fondo. Qui il pezzo si trova guardando com'è fatto il file
(con `ast`), mai contando le righe: se qualcuno aggiunge o toglie righe nel programma,
la prova trova lo stesso il suo pezzo. Il codice restituito tiene i numeri di riga veri del
file, così gli errori e la copertura puntano alla riga giusta.
"""
import ast
from pathlib import Path


def _istruzioni(percorso) -> tuple:
    testo = Path(percorso).read_text()
    return testo, ast.parse(testo, filename=str(percorso)).body


def _compila(nodo: ast.stmt, percorso):
    modulo = ast.Module(body=[nodo], type_ignores=[])
    return compile(modulo, str(percorso), "exec")


def _e_blocco_main(nodo: ast.stmt) -> bool:
    if not isinstance(nodo, ast.If):
        return False
    prova = nodo.test
    return (isinstance(prova, ast.Compare) and isinstance(prova.left, ast.Name) and prova.left.id == "__name__"
            and len(prova.ops) == 1 and isinstance(prova.ops[0], ast.Eq)
            and len(prova.comparators) == 1 and isinstance(prova.comparators[0], ast.Constant)
            and prova.comparators[0].value == "__main__")


def blocco_finale(percorso):
    """Codice compilato dell'ultimo `if __name__ == "__main__":` del file, con i numeri di riga veri."""
    _, corpo = _istruzioni(percorso)
    trovati = [n for n in corpo if _e_blocco_main(n)]
    if not trovati:
        raise LookupError(f'non trovo il blocco finale `if __name__ == "__main__":` in {percorso}')
    return _compila(trovati[-1], percorso)


def blocco_che_comincia_con(percorso, testo: str):
    """Codice compilato della prima istruzione di primo livello che comincia con `testo`, tutta intera."""
    sorgente, corpo = _istruzioni(percorso)
    for nodo in corpo:
        if (ast.get_source_segment(sorgente, nodo) or "").startswith(testo):
            return _compila(nodo, percorso)
    raise LookupError(f"non trovo il blocco che comincia con {testo!r} in {percorso}")
