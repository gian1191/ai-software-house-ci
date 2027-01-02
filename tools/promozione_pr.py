"""Prima di promuovere: ci dev'essere la PR sviluppo→main, perché Sonar (piano gratuito) analizza solo main e le PR.

Senza quella PR il controllo Sonar di sviluppo viene saltato e la promozione passerebbe senza nessun controllo.
Se la PR manca la apre e rimanda la promozione al giro dopo, quando Sonar e la CI hanno avuto il tempo di rispondere.
Con la copia pubblica accesa i controlli e Sonar si leggono dalla copia: promozione_giro apre la PR e va avanti (C113).
Se `gh` non risponde non blocca (la casa non deve fermarsi per un problema di GitHub).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import ambiente_pulito, promozione_elenco

TITOLO = "Promozione sviluppo → main (controllo Sonar)"
CORPO = "PR tenuta aperta dalla promozione: serve a far analizzare sviluppo da Sonar prima di portare la produzione in main."


def chiudi_inutili(cartella: Path, esegui=subprocess.run) -> str | None:
    """Niente da promuovere: la PR sviluppo→main non serve a nessuno. La chiude SENZA cancellare il ramo (sviluppo non si cancella mai)."""
    try:
        r = esegui(["gh", "pr", "list", "--head", "sviluppo", "--base", "main", "--state", "open", "--json", "number"],
                   cwd=str(cartella), capture_output=True, text=True)
        if r.returncode != 0:
            return None
        aperte = json.loads(r.stdout or "[]")
        if not aperte:
            return None
        numero = str(aperte[0]["number"])
        c = esegui(["gh", "pr", "close", numero, "--comment", "Chiusa: main è già uguale alla produzione di sviluppo, niente da promuovere. Il ramo sviluppo resta."],
                   cwd=str(cartella), capture_output=True, text=True)
    except (OSError, ValueError, KeyError):
        return None
    return f"chiusa la PR {numero} sviluppo→main: niente da promuovere" if c.returncode == 0 else None


def assicura(cartella: Path, esegui=subprocess.run) -> str | None:
    """None se la PR c'è già o non si può sapere; altrimenti la riga che dice che è stata appena aperta."""
    try:
        r = esegui(["gh", "pr", "list", "--head", "sviluppo", "--base", "main", "--state", "open", "--json", "number"],
                   cwd=str(cartella), capture_output=True, text=True)
        if r.returncode != 0:
            return None
        titoli = promozione_elenco.modifiche(cwd=str(cartella), esegui=esegui)
        titolo = ambiente_pulito.copri(promozione_elenco.titolo_pr(titoli))
        corpo = ambiente_pulito.copri(promozione_elenco.corpo_pr(titoli, CORPO))  # S33
        aperte = json.loads(r.stdout or "[]")
        if aperte:
            if titoli:  # aggiorna l'elenco delle PR incluse
                esegui(["gh", "pr", "edit", str(aperte[0]["number"]), "--title", titolo, "--body", corpo],
                       cwd=str(cartella), capture_output=True, text=True)
            return None
        c = esegui(["gh", "pr", "create", "--head", "sviluppo", "--base", "main", "--title", titolo, "--body", corpo],
                   cwd=str(cartella), capture_output=True, text=True)
    except (OSError, ValueError):
        return None
    if c.returncode != 0:
        return None
    return "promozione rimandata: aperta la PR sviluppo→main, Sonar la controlla e al prossimo giro si promuove"
