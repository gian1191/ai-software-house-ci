#!/usr/bin/env python3
"""Hook PreToolUse (Bash): se cambia il codice, devono cambiare anche i documenti (tecnico e semplice).

Al `land` blocca; al `git commit` avvisa soltanto."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import doc_obbligatoria  # le regole sono quelle del land: un solo posto

_e_codice = doc_obbligatoria.e_codice  # nome usato anche da registro_novita.py

# B57: anche con `bash`/`sh` davanti allo script, e con `-c chiave=valore` fra `git` e `commit`
COMANDO = re.compile(r"(?:^|&&|\|\||;|\n)\s*(?:(?:(?:ba)?sh\s+)?(?:\S*/)?session_sync\.sh\s+(land)\b"
                     r"|git\s+(?:-[Cc]\s+\S+\s+)*(commit)\b)")


def decidi(comando, file_cambiati):
    trovato = COMANDO.search(comando or "")
    if not trovato:
        return None
    mancano = doc_obbligatoria.manca_documentazione(file_cambiati)
    if not mancano:
        return None
    azione = "blocca" if trovato.group(1) else "avvisa"  # al commit si può ancora scrivere i documenti
    return (azione, mancano[0])


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if not COMANDO.search(comando):
        return None
    cwd = evento.get("cwd")
    file_cambiati = set()
    for argomenti in (("diff", "--name-only", "--cached"), ("diff", "--name-only"),
                      ("diff", "--name-only", f"{comune.riferimento()}...HEAD")):
        file_cambiati.update(comune.git(cwd, *argomenti).splitlines())
    return decidi(comando, sorted(file_cambiati))


if __name__ == "__main__":
    comune.esegui(da_evento)
