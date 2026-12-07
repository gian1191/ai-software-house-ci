#!/usr/bin/env python3
"""Hook PreToolUse (creazione PR): BLOCCA l'apertura di una PR senza la prova del verde sul repo pubblico.

Le Actions del repo privato sono ferme (minuti finiti): la CI privata è rossa anche se il codice è buono.
Il verde vero sta nella copia pubblica (`tools/controlli_pubblici.py`): accetta i rami della casa `ai-house/<nome>`
e quelli delle sessioni di Claude `ai/<nome>`, così come sono.
Passa solo se il testo della PR (corpo, comando o strumento) contiene la riga «Verde pubblico: True», scritta
dopo aver letto `tools.controlli_pubblici pr ...`. Spento solo se
`runs/controlli-pubblici.txt` esiste e non contiene 1 (interruttore spento di proposito).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
import tetto_pr_aperte

PROVA = re.compile(r"Verde pubblico:\s*True\b", re.IGNORECASE)
AVVISO = ("PR bloccata: manca la riga «Verde pubblico: True» nel corpo. "
          "Il verde di questa PR non si legge dalla CI del repo privato (minuti GitHub finiti, resta rossa). "
          "Si legge dal repo pubblico, con il ramo della PR così com'è: ai-house/<nome> (casa) oppure ai/<nome> "
          "(sessione di Claude). Dal Mac `.venv/bin/python -m tools.controlli_pubblici pr <ramo> <base>` "
          "(per esempio `pr ai/<nome> sviluppo`) stampa True, False o Attesa. "
          "Apri la PR solo dopo True e scrivi nel corpo «Verde pubblico: True»; se da qui non raggiungi il pubblico, "
          "dillo a Titolare con il comando completo e non spingere correzioni per una CI rossa dovuta ai minuti. "
          "Pubblicare con `land` e fare l'unione spetta a lui o alla casa.")


def spento(radice):
    """Vero solo se l'interruttore c'è ed è stato messo a qualcosa di diverso da 1."""
    try:
        with open(os.path.join(radice, "runs", "controlli-pubblici.txt"), encoding="utf-8") as f:
            return f.read().strip() != "1"
    except OSError:
        return False


def da_evento(evento):
    if not tetto_pr_aperte.apre_una_pr(evento):
        return None
    comune_git = comune.git(evento.get("cwd"), "rev-parse", "--path-format=absolute", "--git-common-dir")
    if comune_git and spento(os.path.dirname(comune_git)):
        return None
    testo = comune.campo(evento, "command") + json.dumps(evento.get("tool_input") or {}, ensure_ascii=False)
    if PROVA.search(testo):
        return None
    return ("blocca", AVVISO)


if __name__ == "__main__":
    comune.esegui(da_evento)
