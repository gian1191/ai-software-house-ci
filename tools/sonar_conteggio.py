"""Conta le segnalazioni aperte su main in SonarCloud e dice se sono aumentate.

Uso: python -m tools.sonar_conteggio salva      # ricorda il numero attuale come buono
     python -m tools.sonar_conteggio controlla  # esce con 1 se il numero è salito
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE = "https://sonarcloud.io/api"
CASA = Path(__file__).resolve().parent.parent
PROGETTO = "gian1191_ai-software-house"
FILE_BUONO = CASA / "runs" / "sonar-numero-buono.txt"


def peggiorato(prima: int, dopo: int) -> bool:
    """Vero se dopo la pubblicazione ci sono più segnalazioni di prima."""
    return dopo > prima


def conta_aperte() -> int:
    load_dotenv(CASA / ".env")
    params_sonar: dict[str, str | int] = {
        "componentKeys": PROGETTO,
        "branch": "main",
        "resolved": "false",
        "ps": 1,
    }
    risposta = requests.get(
        f"{BASE}/issues/search",
        params=params_sonar,
        auth=(os.environ["SONAR_TOKEN"], ""),
        timeout=30,
    )
    risposta.raise_for_status()
    return int(risposta.json()["paging"]["total"])


def numero_buono() -> int | None:
    if not FILE_BUONO.is_file():
        return None
    return int(FILE_BUONO.read_text(encoding="utf-8").strip())


def main(argv: list[str]) -> int:
    comando = argv[0] if argv else "controlla"
    adesso = conta_aperte()
    if comando == "salva":
        FILE_BUONO.write_text(f"{adesso}\n", encoding="utf-8")
        print(f"Ricordato: {adesso} segnalazioni aperte su main.")
        return 0
    prima = numero_buono()
    if prima is None:
        FILE_BUONO.write_text(f"{adesso}\n", encoding="utf-8")
        print(f"Nessun numero buono ricordato: ricordo {adesso} segnalazioni aperte.")
        return 0
    if peggiorato(prima, adesso):
        print(f"SONAR PEGGIORATO: da {prima} a {adesso} segnalazioni aperte su main.")
        return 1
    if adesso < prima:
        FILE_BUONO.write_text(f"{adesso}\n", encoding="utf-8")
    print(f"Sonar non peggiorato: {adesso} segnalazioni aperte (prima {prima}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
