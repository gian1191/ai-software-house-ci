"""Legge dalla risposta di un modello i file scritti per intero in blocchi di codice.

Forme accettate: «FILE: percorso» oppure «### percorso» seguiti da un blocco ```...```.
Il testo fuori dai blocchi si ignora; un blocco senza chiusura si scarta;
i percorsi assoluti o con «..» si scartano. Non chiama modelli e non scrive file.
"""
import re

_INTESTAZIONE = re.compile(r"^(?:FILE:|###)\s*`?([^\s`]+)`?\s*$")


def _percorso_valido(percorso: str) -> bool:
    if not percorso or percorso.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", percorso):
        return False
    return ".." not in re.split(r"[/\\]", percorso)


def leggi_file_interi(testo: str) -> list[tuple[str, str]]:
    """Restituisce le coppie (percorso, contenuto) dei blocchi chiusi."""
    risultato: list[tuple[str, str]] = []
    righe = testo.splitlines()
    i = 0
    while i < len(righe):
        trovato = _INTESTAZIONE.match(righe[i].strip())
        if not trovato or i + 1 >= len(righe) or not righe[i + 1].strip().startswith("```"):
            i += 1
            continue
        percorso = trovato.group(1)
        corpo: list[str] = []
        j = i + 2
        while j < len(righe) and not righe[j].strip().startswith("```"):
            corpo.append(righe[j])
            j += 1
        if j >= len(righe):
            break  # blocco senza chiusura: scartato
        if _percorso_valido(percorso):
            risultato.append((percorso, "\n".join(corpo) + "\n"))
        i = j + 1
    return risultato
