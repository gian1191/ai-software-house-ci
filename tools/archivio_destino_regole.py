"""Che fine fa il lavoro archiviato che nessuno riprende. Solo regole, nessun comando."""
from __future__ import annotations

from tools import ordine_semplice

FATTO, ATTESA, RILAVORA = "già fatto", "in attesa", "rilavorazione"
SPEZZA, SCARTA = "spezzatore", "scartato"
MAX_FILE = 5
MAX_RIGHE = 300
BOCCIATURE = 2
TENTATIVI_SPEZZA = 2


def misura(patch: str) -> tuple[int, int]:
    """(file toccati, righe aggiunte) di una patch di git."""
    righe = patch.splitlines()
    file = sum(1 for r in righe if r.startswith("diff --git "))
    aggiunte = sum(1 for r in righe if r.startswith("+") and not r.startswith("+++"))
    return file, aggiunte


def bocciature(ordine: str, righe_stato: list[str]) -> int:
    return sum(1 for r in righe_stato if r.startswith(f"{ordine}:") and "non approvato" in r)


def troppo_grande(testo: str, patch: str) -> bool:
    file, aggiunte = misura(patch)
    return file > MAX_FILE or aggiunte > MAX_RIGHE or ordine_semplice.messaggio(testo) is not None


def decidi(caso: dict) -> tuple[str, str]:
    """(destino, perché). Il caso ha: fatto, in_fila, testo, ordine, patch, righe_stato, gia_rifatto, tentativi."""
    ordine = caso["ordine"]
    if caso["fatto"]:
        return FATTO, caso["fatto"]
    if caso["in_fila"]:
        return ATTESA, "l'ordine è ancora in fila"
    if not caso["testo"]:
        return SCARTA, "il testo del lavoro non si trova più"
    if "-spezzato" in ordine:
        return SCARTA, "era già un pezzo di un ordine spezzato"
    if caso["tentativi"] >= TENTATIVI_SPEZZA:
        return SCARTA, "due tentativi di spezzarlo falliti"
    if troppo_grande(caso["testo"], caso["patch"]):
        return SPEZZA, "è troppo grande"
    if caso["gia_rifatto"] or ordine.startswith("rilavora-") or bocciature(ordine, caso["righe_stato"]) >= BOCCIATURE:
        return SPEZZA, "è già fallito più volte"
    return RILAVORA, "è piccolo e non è mai stato rifatto"
