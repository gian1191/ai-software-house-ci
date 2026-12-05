import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools import copia_accesa, sonar_gate_condizioni

load_dotenv()
SONAR_URL = "https://sonarcloud.io/api/issues/search"
COMPONENT_KEY = "gian1191_ai-software-house"
CASA = Path(__file__).resolve().parent.parent


def issue_aperte_pr(numero: int, token: str) -> int:
    componente = copia_accesa.progetto_sonar(CASA, COMPONENT_KEY)
    if componente != COMPONENT_KEY:  # nella copia la richiesta ha un altro numero
        gemella = sonar_gate_condizioni.pr_nella_copia(token, numero)
        if gemella is None:
            raise LookupError(f"la copia pubblica non ha analizzato la PR {numero}")
        numero = gemella
    params: dict[str, str | int] = {
        "componentKeys": componente,
        "pullRequest": str(numero),
        "resolved": "false",
        "ps": 1,
    }
    r = requests.get(SONAR_URL, params=params, auth=(token, ""), timeout=30)
    r.raise_for_status()
    return r.json().get("paging", {}).get("total", 0)


def main(argv: list[str]) -> int:
    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN non impostato")
        return 1
    if len(argv) < 1:
        print("Uso: python -m tools.sonar_pr <numero_pr>")
        return 1
    numero = int(argv[0])
    try:
        totale = issue_aperte_pr(numero, token)
    except LookupError as errore:
        print(f"Sonar non letto: {errore}")
        return 1
    print(f"Sonar sulla PR {numero}: {totale} issue aperte")
    return 1 if totale > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
