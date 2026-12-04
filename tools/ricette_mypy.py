"""Istruzione precisa per gli errori mypy più comuni che il modello ripete ciclo dopo ciclo."""
import re

from tools import ricetta_nome_mancante

RICETTE = {
    "no-redef": "«{nome}» è definito due volte in {file}: tieni UNA sola definizione (togli o rinomina l'altra), non riscrivere il resto del file.",
    "union-attr": "In {file} riga {riga} il valore può essere None: aggiungi prima un controllo (`if x is not None:` o `x or ''`).",
    "var-annotated": "In {file} riga {riga} aggiungi il tipo alla variabile vuota, ad esempio `nome: dict[str, int] = {{}}`.",
}
MODELLO = re.compile(r"(?<![\w/.])([\w/.]{1,200}\.py):(\d{1,6}): error: (.{1,500}?)(?<=\S)\s{1,20}\[([\w-]{1,60})\]")


def istruzione(feedback: str, massimo: int = 4) -> str:
    """Una riga di ricetta per ogni errore mypy riconosciuto (nessun duplicato), vuota se non ce ne sono."""
    righe: list[str] = []
    viste: set[tuple[str, str]] = set()
    for file, riga, messaggio, codice in MODELLO.findall(feedback):
        ricetta = RICETTE.get(codice)
        if not ricetta or (file, messaggio) in viste:
            continue
        viste.add((file, messaggio))
        nome = (re.search(r'Name "(\w+)"', messaggio) or re.search(r"(\w+)", messaggio))
        righe.append("- " + ricetta.format(file=file, riga=riga, nome=nome.group(1) if nome else ""))
        if len(righe) >= massimo:
            break
    if righe:
        return "Come correggere:\n" + "\n".join(righe)
    return ricetta_nome_mancante.istruzione(feedback, massimo)
