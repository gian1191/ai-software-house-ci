"""Modulo per l'elenco degli ordini da spezzare."""
from pathlib import Path
from typing import List

from tools.percorsi_ordini import cartella_ordini
from tools import spezza_dopo_bocciature


ESAURITE = "riprese esaurite"  # scritta da fila_ripresa: riprovato abbastanza, ora si divide
PERCORSO_PREDEFINITO = cartella_ordini(Path("runs")) / "fila-stato.txt"


def _leggi_righe(percorso: Path) -> List[str]:
    """Legge le righe non vuote da un file."""
    if not percorso.exists():
        return []
    testo = percorso.read_text(encoding="utf-8")
    return [riga.strip() for riga in testo.splitlines() if riga.strip()]


def _nome_riga(riga: str) -> str:
    """Nome dell'ordine: quello che sta prima dei due punti («nome: finito ...»), senza i due punti.

    Il registro vero scrive «nome: avviato ...»: prima il nome veniva letto con i due punti
    attaccati e la regola di spezza_dopo_bocciature non trovava mai nessuna riga.
    """
    if ":" in riga:
        return riga.split(":", 1)[0].strip()
    return riga.split()[0] if riga.split() else ""


def nomi(percorso: Path = PERCORSO_PREDEFINITO) -> List[str]:
    """
    Restituisce i nomi degli ordini senza duplicati, nell'ordine di prima comparsa.

    Args:
        percorso: Percorso del file di stato (default: runs/fila-stato.txt).

    Returns:
        Lista di nomi univoci nell'ordine in cui appaiono.
    """
    righe = _leggi_righe(percorso)
    visti: set[str] = set()
    risultato: List[str] = []
    for riga in righe:
        nome = _nome_riga(riga)
        if nome and nome not in visti:
            visti.add(nome)
            risultato.append(nome)
    return risultato


def _saltato_per_troppi_file(righe_nome: List[str]) -> bool:
    """True se l'ultima riga dell'ordine è «SALTATO ... cita N file diversi»: troppo grande, lo spezzatore lo divide."""
    ultima = righe_nome[-1]
    return ": SALTATO" in ultima and "file diversi (massimo" in ultima


def da_spezzare(percorso: Path = PERCORSO_PREDEFINITO) -> List[str]:
    """
    Restituisce la lista dei nomi che vanno spezzati secondo la regola.

    La regola usa `tools.spezza_dopo_bocciature.azione(nome, righe)` che
    restituisce "spezza" per gli ordini da spezzare.

    Args:
        percorso: Percorso del file di stato (default: runs/fila-stato.txt).

    Returns:
        Lista di nomi da spezzare, nell'ordine in cui appaiono nel file.
    """
    righe = _leggi_righe(percorso)
    # Raggruppa le righe per nome d'ordine
    righe_per_nome: dict[str, List[str]] = {}
    for riga in righe:
        nome = _nome_riga(riga)
        if not nome:
            continue
        righe_per_nome.setdefault(nome, []).append(riga)

    risultato: List[str] = []
    for nome, righe_nome in righe_per_nome.items():
        esaurito = ": SALTATO" in righe_nome[-1] and ESAURITE in righe_nome[-1]
        if esaurito or spezza_dopo_bocciature.azione(nome, righe_nome) == "spezza" or _saltato_per_troppi_file(righe_nome):
            risultato.append(nome)
    return risultato


