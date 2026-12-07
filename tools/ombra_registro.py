"""Registro del modo ombra: scrive le righe del calcolo mirato e dell'esito della suite vera."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

FILE_REGISTRO = Path('runs/land-ombra.log')
NON_CALCOLABILE = 'non calcolabile'


def descrivi(esito: dict) -> str:
    """La frase che racconta un esito del calcolo all'ombra."""
    if esito['motivo'] == NON_CALCOLABILE:
        return f'ombra: {NON_CALCOLABILE}'
    if esito['suite_intera']:
        return f"ombra: suite intera ({esito['motivo']})"
    moduli = esito['moduli']
    return f"ombra: mirato {len(moduli)} moduli [{','.join(moduli)}]"


def _aggiungi(frase: str, file: Path) -> str:
    riga = f'{datetime.now():%Y-%m-%d %H:%M:%S} {frase}'
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open('a', encoding='utf-8') as registro:
        registro.write(riga + '\n')
    return riga


def scrivi_riga(esito: dict, file: Path = FILE_REGISTRO) -> str:
    """Aggiunge al registro una sola riga per il calcolo e la restituisce."""
    return _aggiungi(descrivi(esito), file)


def registra_esito_suite(passata: bool, secondi: float, file: Path = FILE_REGISTRO) -> str:
    """Aggiunge la riga di confronto con la suite vera e la restituisce."""
    colore = 'VERDE' if passata else 'ROSSO'
    return _aggiungi(f'suite reale: {colore} in {round(secondi)} s', file)
