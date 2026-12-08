"""Controllo Quality Gate e vulnerabilità su main via SonarCloud."""

import os
import sys
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from tools import copia_accesa

BASE = "https://sonarcloud.io/api"
PROGETTO = "gian1191_ai-software-house"


def motivo_blocco(gate: str, vulnerabilita: int, bloccanti: int) -> str | None:
    """Restituisce il motivo del blocco se presente, altrimenti None."""
    if gate != "OK":
        return "il Quality Gate di Sonar su main non è verde"
    if vulnerabilita > 0:
        return f"su main ci sono {vulnerabilita} vulnerabilità di sicurezza aperte"
    if bloccanti > 0:
        return f"su main ci sono {bloccanti} segnalazioni bloccanti aperte"
    return None


def leggi_main(token: str, progetto: str = PROGETTO) -> tuple[str, int, int]:
    """Legge lo stato del Quality Gate e i conteggi vulnerabilità/bloccanti su main."""
    headers: dict[str, str] = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    # Quality Gate status
    qg_url = f"{BASE}/qualitygates/project_status"
    qg_params: dict[str, str] = {"projectKey": progetto, "branch": "main"}
    qg_resp = requests.get(qg_url, params=qg_params, headers=headers, timeout=30)
    qg_resp.raise_for_status()
    gate_status = qg_resp.json().get("projectStatus", {}).get("status", "ERROR")

    # Vulnerabilità aperte
    vuln_url = f"{BASE}/issues/search"
    vuln_params: dict[str, str | int] = {
        "projectKeys": progetto,
        "resolved": "false",
        "types": "VULNERABILITY",
        "ps": 1,
    }
    vuln_resp = requests.get(vuln_url, params=vuln_params, headers=headers, timeout=30)
    vuln_resp.raise_for_status()
    vulnerabilita = vuln_resp.json().get("total", 0)

    # Bloccanti aperti
    blocker_params: dict[str, str | int] = {
        "projectKeys": progetto,
        "resolved": "false",
        "severities": "BLOCKER",
        "ps": 1,
    }
    blocker_resp = requests.get(vuln_url, params=blocker_params, headers=headers, timeout=30)
    blocker_resp.raise_for_status()
    bloccanti = blocker_resp.json().get("total", 0)

    return gate_status, vulnerabilita, bloccanti


def main(argv: list[str]) -> int:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env_path)

    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN mancante: non posso leggere Sonar")
        return 1

    gate, vuln, blocker = leggi_main(token, copia_accesa.progetto_sonar(env_path.parent, PROGETTO))
    motivo = motivo_blocco(gate, vuln, blocker)

    if motivo is not None:
        print(f"SONAR BLOCCA: {motivo}")
        return 1

    print("Sonar su main: pulito")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
