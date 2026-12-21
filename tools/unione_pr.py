"""Regole e ricetta per unire in main una richiesta (PR) di qualunque ramo, ai-house/* o claude/*."""

from __future__ import annotations

import re
import sys

from tools import sonar_correzione
from tools.ramo_base import ramo_base, riferimento
from tools.rami_protetti import comando_cancella, protetto

_TEMA = re.compile(r"[^A-Za-z0-9]+")
# Le PR della casa non scrivono ancora i documenti: per ora solo avviso, così la fila di unione non si ferma.
# Il ritardo lo mostra tools/doc_giro_settimanale.py. Per renderlo bloccante anche per la casa: "DOC_OBBLIGATORIA=blocca".
AVVISO_DOCUMENTI = "DOC_OBBLIGATORIA=avviso"
_RAMO_VALIDO = re.compile(r"^[A-Za-z0-9/_-]+$")
_SHA = re.compile(r"[0-9a-f]{40}")
# G35: senza lo sha controllato dal «sì» la ricetta non ha niente da unire. Con gli spazi dentro, git non lo accetta
# come nome di ramo o di etichetta: nessuno può crearne uno uguale, quindi i controlli della testa e l'unione non
# riescono mai e chi esegue i passi in fila si ferma lì (nel dubbio, niente unione).
NON_LETTA = "nessuno sha letto dal verde"
# I due passi fra lo scarico e l'unione: il ramo di adesso deve essere proprio lo sha del «sì», né più avanti né
# più indietro (una cosa sola è antenata dell'altra in tutti e due i versi solo se sono la stessa).
CONTROLLI_TESTA = ("la richiesta non è andata avanti dopo il sì", "la richiesta non è tornata indietro dopo il sì")


def tema_pr(numero: int) -> str:
    """Nome del tema di lavoro per una richiesta, per esempio «pr-211»."""
    return f"pr-{int(numero)}"


def passi_pr(numero: int, ramo: str, radice: str, richiesta: str, testa: str | None = None) -> list[dict]:
    """Ricetta ordinata per unire la richiesta: verde della copia pubblica, cartella, unione, salvataggio, revisione
    firmata, pubblica, chiudi, cancella ramo.

    Il primo passo chiede il «sì» a tools/verde_per_unire.py (ordine S12): chi esegue i passi in fila e si ferma al
    primo che non riesce, con un «no» non lancia nessun comando di unione. G35: `testa` è lo sha letto da
    verde_per_unire.richiesta() (lo dà `ricetta`). Il «sì» vale per quello sha, l'unione porta quello sha e non il
    ramo com'è in quel momento, e se il ramo si è mosso fra il «sì» e l'unione la ricetta si ferma prima di unire."""
    if not _RAMO_VALIDO.match(ramo):
        raise ValueError("nome ramo non valido")
    if protetto(ramo) or ramo == ramo_base():
        raise ValueError(f"il ramo {ramo!r} è protetto: non si unisce né si cancella")
    if testa is not None and not _SHA.fullmatch(testa):
        raise ValueError("sha della richiesta non valido")
    tema = tema_pr(numero)
    lavoro = f"{radice}/work/{tema}"
    controllo_sonar = [sys.executable, "-m", "tools.sonar_conteggio", "controlla"]
    controllo_duplicazione = [sys.executable, "-m", "tools.sonar_duplicazione", "controlla"]
    verde = [sys.executable, "-m", "tools.verde_per_unire", str(int(numero)), *(["--testa", testa] if testa else [])]
    sha = testa or NON_LETTA
    testa_ferma = [
        {"nome": CONTROLLI_TESTA[0], "comando": ["git", "merge-base", "--is-ancestor", f"origin/{ramo}", sha],
         "cartella": radice},
        {"nome": CONTROLLI_TESTA[1], "comando": ["git", "merge-base", "--is-ancestor", sha, f"origin/{ramo}"],
         "cartella": radice},
    ]
    return [
        {"nome": "verde della copia pubblica", "comando": verde, "cartella": radice},
        {"nome": "crea cartella di lavoro", "comando": ["tools/session_sync.sh", "start", tema], "cartella": radice},
        {"nome": "Sonar prima", "comando": controllo_sonar, "cartella": radice},
        {"nome": "issue Sonar della PR", "comando": [sys.executable, "-m", "tools.sonar_pr", str(numero)], "cartella": radice},
        {"nome": "Gate Sonar della PR", "comando": [sys.executable, "-m", "tools.sonar_gate_condizioni", "pr", str(numero)], "cartella": radice},
        {"nome": "scarica il ramo", "comando": ["git", "fetch", "origin", ramo], "cartella": radice},
        *testa_ferma,
        {"nome": "porta il lavoro", "comando": ["git", "merge", "--squash", sha], "cartella": lavoro},
        {"nome": "salva", "comando": ["git", "commit", "-m", f"Unione automatica della PR {numero}"], "cartella": lavoro},
        {"nome": "documentazione obbligatoria", "comando": ["env", AVVISO_DOCUMENTI, sys.executable, "-m", "tools.doc_obbligatoria", riferimento()], "cartella": lavoro},
        {"nome": "numeri nei documenti", "comando": [sys.executable, "-m", "tools.doc_costanti"], "cartella": lavoro},
        {"nome": "revisione firmata", "comando": [".venv/bin/python", "-m", "tools.revisore_cli", tema, "--richiesta", richiesta], "cartella": lavoro},
        {"nome": "Duplicazione prima", "comando": controllo_duplicazione, "cartella": radice},
        {"nome": "pubblica", "comando": ["env", AVVISO_DOCUMENTI, *(f"{k}={v}" for k, v in sonar_correzione.ambiente_land(richiesta).items()), "tools/session_sync.sh", "land", tema], "cartella": radice},
        {"nome": "Sonar dopo", "comando": controllo_sonar, "cartella": radice},
        {"nome": "Duplicazione dopo", "comando": controllo_duplicazione, "cartella": radice},
        {"nome": "documentazione allineata", "comando": [sys.executable, "-m", "tools.doc_allineata"], "cartella": radice},
        {"nome": "chiudi la cartella", "comando": ["tools/session_sync.sh", "finish", tema], "cartella": radice},
        {"nome": "chiudi la richiesta", "comando": ["gh", "pr", "close", str(numero), "-c", f"Unita in {ramo_base()} con revisione firmata."], "cartella": radice},
        {"nome": "cancella il ramo", "comando": comando_cancella(ramo), "cartella": radice},
    ]


def ricetta(numero: int, ramo: str, radice: str, richiesta: str, leggi=None) -> list[dict]:
    """La ricetta con lo sha letto adesso dalla richiesta (verde_per_unire.richiesta): è quello che il «sì» guarderà
    e che l'unione porterà. Se la richiesta non è di quel ramo: ValueError."""
    if leggi is None:
        from tools import verde_per_unire
        leggi = verde_per_unire.richiesta
    letta = leggi(numero)
    if letta.ramo != ramo:
        raise ValueError(f"la richiesta {int(numero)} è del ramo {letta.ramo!r}, non di {ramo!r}")
    return passi_pr(numero, ramo, radice, richiesta, testa=letta.testa)


def sonar_peggiorato(prima: dict, dopo: dict) -> str | None:
    """Confronta Sonar su main prima e dopo l'unione. Ogni parte: {"gate": "OK"/"ERROR", "nuove": numero}.
    Ferma se il gate era verde e non lo è più, o se le issue nuove sono aumentate. Restituisce il motivo o None."""
    if prima.get("gate") == "OK" and dopo.get("gate") != "OK":
        return "il Quality Gate di Sonar non è più verde dopo l'unione"
    if int(dopo.get("nuove", 0)) > int(prima.get("nuove", 0)):
        return f"dopo l'unione ci sono più issue nuove di Sonar ({prima.get('nuove', 0)} -> {dopo.get('nuove', 0)})"
    return None
