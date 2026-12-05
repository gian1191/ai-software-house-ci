"""Controlla che la percentuale di righe duplicate di main su SonarCloud non salga mai.

Uso: python -m tools.sonar_duplicazione controlla   # esce con 1 se la percentuale è salita
Il valore buono si ricorda da solo e si abbassa quando la percentuale scende.
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools import copia_accesa

BASE = "https://sonarcloud.io/api"
CASA = Path(__file__).resolve().parent.parent
PROGETTO = "gian1191_ai-software-house"
FILE_BUONO = CASA / "runs" / "sonar-duplicazione-buona.txt"


def peggiorato(prima: float, dopo: float) -> bool:
    """Vero se la percentuale di duplicazione è salita (confronto a una cifra decimale)."""
    return round(dopo, 1) > round(prima, 1)


def leggi_percentuale() -> float:
    load_dotenv(CASA / ".env")
    risposta = requests.get(
        f"{BASE}/measures/component",
        params={"component": copia_accesa.progetto_sonar(CASA, PROGETTO), "branch": "main", "metricKeys": "duplicated_lines_density"},
        auth=(os.environ["SONAR_TOKEN"], ""),
        timeout=30,
    )
    risposta.raise_for_status()
    misure = risposta.json()["component"]["measures"]
    return float(misure[0]["value"]) if misure else 0.0


def file_buono() -> Path:
    return copia_accesa.file_del_valore(CASA, FILE_BUONO)


def valore_buono() -> float | None:
    if not file_buono().is_file():
        return None
    return float(file_buono().read_text(encoding="utf-8").strip())


def main(argv: list[str]) -> int:
    try:
        adesso = leggi_percentuale()
    except (KeyError, requests.RequestException) as errore:
        print(f"Non riesco a leggere la duplicazione da Sonar ({type(errore).__name__}): non posso dire che sia a posto.")
        return 1
    prima = valore_buono()
    if prima is None:
        file_buono().write_text(f"{adesso}\n", encoding="utf-8")
        print(f"Nessuna percentuale buona ricordata: ricordo {adesso}% di righe duplicate.")
        return 0
    if peggiorato(prima, adesso):
        print(f"SONAR PEGGIORATO: le righe duplicate sono salite da {prima}% a {adesso}%.")
        return 1
    if adesso < prima:
        file_buono().write_text(f"{adesso}\n", encoding="utf-8")
    print(f"Duplicazione non peggiorata: {adesso}% (prima {prima}%).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
