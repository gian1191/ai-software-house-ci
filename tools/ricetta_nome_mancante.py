"""Ricetta per l'errore ruff F821 «nome non definito»: di solito un import tolto o mai messo."""
import re

MODELLO = re.compile(r"F821 Undefined name `(\w+)`[ \t]*\n[ \t]*-->\s*([\w/.\-]+\.py):(\d+)")


def istruzione(feedback: str, massimo: int = 4) -> str:
    """Una riga per ogni nome non definito (senza doppioni), vuota se non ce ne sono."""
    righe: list[str] = []
    viste: set[tuple[str, str]] = set()
    for nome, file, riga in MODELLO.findall(feedback):
        if (file, nome) in viste:
            continue
        viste.add((file, nome))
        righe.append(
            f"- «{nome}» non è definito in {file} riga {riga}: rimetti la riga di import che hai tolto "
            f"(guarda il file prima della tua modifica) oppure definisci «{nome}»; non toccare altre righe di import."
        )
        if len(righe) >= massimo:
            break
    return "Come correggere:\n" + "\n".join(righe) if righe else ""
