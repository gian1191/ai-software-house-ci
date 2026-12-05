"""Rilegge SonarCloud su main dopo una pubblicazione: esce con 1 se ci sono segnalazioni aperte.

Uso: python -m tools.sonar_main [commit]
Con il commit aspetta (al massimo 10 minuti) che SonarCloud abbia analizzato proprio quello.
"""
import os
import re
import sys
import time
from pathlib import Path

import requests
from requests.exceptions import HTTPError
from dotenv import load_dotenv

from tools import copia_accesa

BASE = "https://sonarcloud.io/api"
CASA = Path(__file__).resolve().parent.parent
PROGETTO = "gian1191_ai-software-house"
ORGANIZZAZIONE = "gian1191"

COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def progetto() -> str:
    return copia_accesa.progetto_sonar(CASA, PROGETTO)


def riassunto(segnalazioni: list[dict], punti_caldi: list[dict]) -> str:
    """Una riga per segnalazione; stringa vuota se non c'è niente da correggere."""
    righe = [f"- {s['type']} {s['severity']} {s['rule']} {s['component'].split(':', 1)[-1]}:{s.get('line')} {s['message']}"
             for s in segnalazioni]
    righe += [f"- PUNTO SICUREZZA {p['securityCategory']} {p['component'].split(':', 1)[-1]}:{p.get('line')} {p['message']}"
              for p in punti_caldi]
    return "\n".join(righe)


def _get(percorso: str, token: str, **parametri):
    risposta = requests.get(f"{BASE}/{percorso}", params=parametri, auth=(token, ""), timeout=30)
    risposta.raise_for_status()
    return risposta.json()


def riga_copertura(token: str) -> str:
    """Riga informativa sulla copertura dei test; non influisce mai sull'esito."""
    try:
        dati = _get("measures/component", token, component=progetto(), branch="main", metricKeys="coverage")
    except (HTTPError, requests.RequestException, ValueError):
        return "Copertura test: non letta (Sonar non risponde)."
    misure = dati.get("component", {}).get("measures", [])
    if not misure:
        return "Copertura test: non misurata (Sonar non ha ricevuto il rapporto)."
    return f"Copertura test: {misure[0]['value']}%."


def analizzato(token: str, commit: str) -> bool:
    dati = _get("project_analyses/search", token, project=progetto(), branch="main", ps=5)
    return any(a.get("revision") == commit for a in dati.get("analyses", []))


def main() -> int:
    load_dotenv(CASA / ".env")
    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN mancante nel .env: non posso rileggere Sonar.")
        return 1
    commit = sys.argv[1] if len(sys.argv) > 1 else ""
    fine = time.time() + 600
    while commit and not analizzato(token, commit) and time.time() < fine:
        time.sleep(30)
    segnalazioni = _get("issues/search", token, componentKeys=progetto(), organization=ORGANIZZAZIONE,
                        branch="main", resolved="false", ps=100)["issues"]
    punti_caldi = _get("hotspots/search", token, projectKey=progetto(), branch="main", status="TO_REVIEW",
                       ps=100).get("hotspots", [])
    print(riga_copertura(token))
    testo = riassunto(segnalazioni, punti_caldi)
    if testo:
        print(f"SonarCloud su main: {len(segnalazioni) + len(punti_caldi)} cose da correggere:\n{testo}")
        return 1
    print("SonarCloud su main: nessuna segnalazione aperta.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
