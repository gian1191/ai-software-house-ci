"""Lettura della fila e del suo stato dalla cartella degli ordini scelta da cartella_ordini."""

from pathlib import Path

from tools.percorsi_ordini import cartella_ordini


def _righe(percorso: Path) -> list[str]:
    """Righe non vuote del file, senza spazi ai lati; elenco vuoto se il file non esiste."""
    if not percorso.is_file():
        return []
    testo = percorso.read_text(encoding='utf-8')
    return [riga.strip() for riga in testo.splitlines() if riga.strip()]


def leggi_fila_ordini(runs_dir: Path) -> list[str]:
    """Ordini attivi della fila, nell'ordine in cui appaiono."""
    return [r for r in _righe(cartella_ordini(runs_dir) / 'fila.txt') if not r.startswith('#')]


def leggi_stato_ordini(runs_dir: Path) -> dict[str, str]:
    """Per ogni nome, quello che segue i due punti nella sua ultima riga di stato."""
    stato = {}
    for riga in _righe(cartella_ordini(runs_dir) / 'fila-stato.txt'):
        nome, separatore, resto = riga.partition(':')
        if separatore:
            stato[nome.strip()] = resto.strip()
    return stato
