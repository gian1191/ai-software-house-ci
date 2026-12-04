"""Modulo per la gestione della coda di pubblicazione."""

import re
from pathlib import Path
from typing import Callable

from tools.percorsi import cartella_ordini


def filtra_coda(
    coda: list[str], stato_pr: Callable[[int], str], percorso_da_rivedere: str | Path | None = None
) -> tuple[list[str], list[str]]:
    """
    Filtra la coda di temi in da_pubblicare e ferme.

    Un tema "pr-N" è "fermo" (non da pubblicare) se:
    - la PR N è MERGED
    - la PR N è CLOSED
    - la PR N è OPEN ma il ramo ai-house/* è rifiutato (presente in pr-da-rivedere.txt)

    I temi senza numero (es. "doc-tutto") restano da pubblicare.

    Args:
        coda: Lista di nomi tema (es. ["pr-297", "pr-300", "doc-tutto"])
        stato_pr: Funzione che dato un numero PR restituisce lo stato ("MERGED", "CLOSED", "OPEN", ecc.)
        percorso_da_rivedere: Percorso al file pr-da-rivedere.txt (default: cartella_ordini()/pr-da-rivedere.txt)

    Returns:
        Tupla (da_pubblicare, ferme)
    """
    da_pubblicare = []
    ferme = []

    # Determina il percorso del file pr-da-rivedere.txt
    if percorso_da_rivedere is None:
        path_rivedere = cartella_ordini() / "pr-da-rivedere.txt"
    else:
        path_rivedere = Path(percorso_da_rivedere)

    # Legge i numeri PR rifiutati dal file pr-da-rivedere.txt
    pr_rifiutati = set()
    if path_rivedere.exists():
        contenuto = path_rivedere.read_text(encoding="utf-8")
        for riga in contenuto.splitlines():
            riga = riga.strip()
            if riga.startswith("pr-"):
                try:
                    num = int(riga[3:])
                    pr_rifiutati.add(num)
                except ValueError:
                    pass

    for tema in coda:
        # Estrae il numero PR dal tema "pr-N"
        match = re.match(r"^pr-(\d+)$", tema, re.IGNORECASE)
        if not match:
            # Tema senza numero PR (es. "doc-tutto") -> da pubblicare
            da_pubblicare.append(tema)
            continue

        num_pr = int(match.group(1))
        stato = stato_pr(num_pr)

        if stato in ("MERGED", "CLOSED"):
            ferme.append(tema)
        elif stato == "OPEN" and num_pr in pr_rifiutati:
            # PR aperta ma rifiutata (ramo ai-house/* in pr-da-rivedere.txt)
            ferme.append(tema)
        else:
            da_pubblicare.append(tema)

    return da_pubblicare, ferme


def esito_giro(righe: list[str]) -> str:
    """
    Calcola l'esito del giro di allineamento PR.

    Args:
        righe: Lista di righe dal file allinea-pr-stato.txt

    Returns:
        Stringa nel formato "unite N, rifiutate M, ferme K"

    Note:
        - "PR 393 unita" conta come 1 unita
        - Righe con solo "FINITO" non contano come unite
        - "rifiutate" conta le righe con "rifiutat" (rifiutata, rifiutato, ecc.)
        - "ferme" conta le righe con "ferma" o "bloccata"
    """
    unite = 0
    rifiutate = 0
    ferme = 0

    for riga in righe:
        riga = riga.strip()
        if not riga:
            continue

        # Salta righe che sono solo "FINITO"
        if riga == "FINITO":
            continue

        # Conta unite: "PR 393 unita" (case insensitive)
        if re.search(r"PR\s+\d+\s+unita", riga, re.IGNORECASE):
            unite += 1
            continue

        # Conta rifiutate: contiene "rifiutat"
        if "rifiutat" in riga.lower():
            rifiutate += 1
            continue

        # Conta ferme: contiene "ferma" o "bloccata"
        if "ferma" in riga.lower() or "bloccata" in riga.lower():
            ferme += 1
            continue

    return f"unite {unite}, rifiutate {rifiutate}, ferme {ferme}"


if __name__ == "__main__":
    # Test rapido manuale
    print("Test filtra_coda:")
    coda_test = ["pr-297", "pr-300", "pr-310", "doc-tutto", "pr-390"]

    def stato_finto(n):
        if n == 297:
            return "MERGED"
        if n == 300:
            return "CLOSED"
        if n == 310:
            return "OPEN"
        if n == 390:
            return "OPEN"
        return "UNKNOWN"

    # Crea file temporaneo pr-da-rivedere.txt con pr-310
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        path_test = Path(d) / "pr-da-rivedere.txt"
        path_test.write_text("pr-310\n", encoding="utf-8")
        da_pub, ferme = filtra_coda(coda_test, stato_finto, path_test)
        print(f"  da_pubblicare: {da_pub}")
        print(f"  ferme: {ferme}")

    print("\nTest esito_giro:")
    righe_test = [
        "PR 393 unita",
        "PR 394 rifiutata",
        "PR 395 ferma",
        "FINITO",
        "PR 396 unita",
        "qualcosa bloccata",
    ]
    print(f"  {esito_giro(righe_test)}")
