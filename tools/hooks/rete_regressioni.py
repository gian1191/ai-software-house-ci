#!/usr/bin/env python3
"""Hook PreToolUse (Bash): la rete anti-regressione prima di pubblicare, per Claude e per la casa.

Al `land` blocca, al `git commit` avvisa soltanto. Controlli (gli stessi del land, quelli veloci):
  - una correzione («Correzione/Fix/Risolve») deve portare una prova in tests/ (tools/fix_con_prova.py);
  - una novità non deve togliere funzioni ancora usate né far sparire prove (tools/non_rompere.py);
  - JavaScript dell'Ufficio o script shell toccati senza nessuna prova nuova (tests/js/ per il JS, tests/ per la shell).
La copertura per riga di JS e shell e le prove dei file dipendenti restano nel land (sono lente)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import fix_con_prova, non_rompere

COMANDO = re.compile(r"(?:^|&&|\|\||;|\n)\s*(?:(?:\S*/)?session_sync\.sh\s+(land)\b|git\s+(?:-C\s+\S+\s+)?(commit)\b)")
MESSAGGIO = re.compile(r"""-m\s+(?:"([^"]*)"|'([^']*)')""")


def prove_mancanti(file_cambiati):
    """JavaScript o shell cambiati senza una prova cambiata accanto: copertura vincolata anche per ciò che non è Python."""
    js = [f for f in file_cambiati if f.startswith("templates/") and f.endswith(".js")]
    sh = [f for f in file_cambiati if f.endswith(".sh")]
    problemi = []
    if js and not any(f.startswith("tests/js/") for f in file_cambiati):
        problemi.append(f"JavaScript cambiato senza prove in tests/js/: {js[0]}")
    if sh and not any(f.startswith("tests/") for f in file_cambiati):
        problemi.append(f"script shell cambiato senza prove in tests/: {sh[0]}")
    return problemi


def decidi(comando, messaggi, file_cambiati, problemi_consolidato):
    """None se va bene, altrimenti (azione, motivo): blocca al land, avvisa al commit."""
    trovato = COMANDO.search(comando or "")
    if not trovato:
        return None
    problemi = [f"correzione senza prova in tests/: {t}" for t in fix_con_prova.controlla(messaggi, file_cambiati)]
    problemi += list(problemi_consolidato)
    problemi += prove_mancanti(file_cambiati)
    if not problemi:
        return None
    azione = "blocca" if trovato.group(1) else "avvisa"
    return (azione, "Rete anti-regressione: " + "; ".join(problemi[:3])
            + " (esenzioni: `senza-prova: <motivo>`, `test-prove-tolte: <motivo>` nel messaggio del commit)")


def _controlla(evento):
    """(risposta, frase sul controllo caduto o testo vuoto)."""
    comando = comune.campo(evento, "command")
    if not COMANDO.search(comando):
        return None, ""
    cwd = evento.get("cwd") or "."
    base = comune.riferimento()
    messaggi = comune.git(cwd, "log", "--format=%B%x00", f"{base}..HEAD").split("\x00")
    messaggi += [a or b for a, b in MESSAGGIO.findall(comando)]  # il commit che si sta per fare
    file_cambiati = set()
    for argomenti in (("diff", "--name-only", "--cached"), ("diff", "--name-only"), ("diff", "--name-only", f"{base}...HEAD")):
        file_cambiati.update(comune.git(cwd, *argomenti).splitlines())
    guasto = ""
    try:
        consolidato = non_rompere.problemi(base, __import__("pathlib").Path(cwd))
    except Exception as errore:
        consolidato, guasto = [], f"non riesco a fare il controllo «non rompere» ({type(errore).__name__})"
    return decidi(comando, messaggi, sorted(file_cambiati), consolidato), guasto


def da_evento(evento):
    """La risposta dei controlli che si sono potuti fare."""
    return _controlla(evento)[0]


def risposta(evento):
    """Come `da_evento`, ma dice anche se un controllo è caduto: «non ho potuto guardare» non è «nessun problema»."""
    esito, guasto = _controlla(evento)
    if not guasto:
        return esito
    if esito is None:  # si passa, ma dicendolo
        return ("avvisa", f"Rete anti-regressione: {guasto}. Il comando parte lo stesso: dillo a Titolare.")
    return (esito[0], f"{esito[1]}. Inoltre {guasto}")


if __name__ == "__main__":
    comune.esegui(risposta)
