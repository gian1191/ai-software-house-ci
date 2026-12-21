"""Legge TUTTE le condizioni del Quality Gate di SonarCloud (main o una PR), senza un elenco fisso.

Uso: python -m tools.sonar_gate_condizioni main
     python -m tools.sonar_gate_condizioni pr <numero>
Esce con 0 se nessuna condizione bloccante è rossa, con 1 se almeno una lo è (o se Sonar non risponde).
Le condizioni di copertura sono informative finché il file regole/sonar-copertura-bloccante.txt non esiste.
"""
import os
import subprocess
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE = "https://sonarcloud.io/api"
PROGETTO = "gian1191_ai-software-house"
CASA = Path(__file__).resolve().parent.parent
FILE_IGNORA = CASA / "runs" / "sonar-gate-ignora.txt"
FILE_COPERTURA_BLOCCA = CASA / "regole" / "sonar-copertura-bloccante.txt"
ROSSI = ("ERROR", "WARN")
SIMBOLI = {"GT": ">", "LT": "<", "EQ": "=", "NE": "!="}


def chiavi_ignorate(percorso: Path = FILE_IGNORA) -> set[str]:
    """Chiavi delle condizioni escluse a mano (una per riga, # per i commenti)."""
    if not percorso.is_file():
        return set()
    righe = percorso.read_text(encoding="utf-8").splitlines()
    return {r.split("#")[0].strip() for r in righe if r.split("#")[0].strip()}


def copertura_bloccante(percorso: Path = FILE_COPERTURA_BLOCCA) -> bool:
    """Vero solo dopo la decisione di rendere la copertura bloccante (file creato da sonar-100/9)."""
    return percorso.is_file()


def e_di_copertura(chiave: str) -> bool:
    return "coverage" in chiave


def _riga(cond: dict) -> str:
    simbolo = SIMBOLI.get(cond.get("comparator", ""), cond.get("comparator", "?"))
    return (
        f"{cond.get('metricKey', '?')}: valore {cond.get('actualValue', 'n/d')}, "
        f"soglia {simbolo} {cond.get('errorThreshold', 'n/d')}"
    )


def separa_condizioni(
    stato: dict, ignorate: set[str] | None = None, copertura_blocca: bool = False
) -> tuple[list[str], list[str]]:
    """(bloccanti, informative): righe «chiave: valore X, soglia > Y» delle condizioni rosse."""
    ignorate = ignorate or set()
    bloccanti: list[str] = []
    informative: list[str] = []
    for cond in stato.get("projectStatus", {}).get("conditions", []):
        chiave = cond.get("metricKey", "?")
        if cond.get("status") not in ROSSI or chiave in ignorate:
            continue
        if e_di_copertura(chiave) and not copertura_blocca:
            informative.append(_riga(cond))
        else:
            bloccanti.append(_riga(cond))
    return bloccanti, informative


def ignorate_usate(stato: dict, ignorate: set[str] | None = None) -> list[str]:
    """Le condizioni rosse che non contano solo perché scritte in runs/sonar-gate-ignora.txt (K15: si dicono sempre)."""
    return [_riga(cond) for cond in stato.get("projectStatus", {}).get("conditions", [])
            if cond.get("status") in ROSSI and cond.get("metricKey", "?") in (ignorate or set())]


def esito(
    stato: dict, ignorate: set[str] | None = None, copertura_blocca: bool = False
) -> tuple[bool, str]:
    """(superato, testo). Se Sonar non ha ancora l'analisi, NON è superato."""
    if "projectStatus" not in stato:
        return False, "Sonar non ha ancora un'analisi da leggere (riprova tra qualche minuto)"
    bloccanti, informative = separa_condizioni(stato, ignorate, copertura_blocca)
    coda = ""
    if informative:
        coda = "\nInformativa (non blocca): " + "; ".join(informative)
    saltate = ignorate_usate(stato, ignorate)
    if saltate:  # K15: ogni uso del file resta scritto nel registro di chi lancia il controllo
        coda += f"\nIgnorata a mano ({FILE_IGNORA.name}): " + "; ".join(saltate)
    if bloccanti:
        return False, "Condizioni rosse del Quality Gate:\n- " + "\n- ".join(bloccanti) + coda
    sezione = stato["projectStatus"]
    if sezione.get("status") == "ERROR" and not sezione.get("conditions"):
        return False, "Il Quality Gate è rosso ma Sonar non elenca le condizioni"
    return True, "Quality Gate: nessuna condizione bloccante rossa" + coda


def leggi_stato(token: str, pr: int | None = None, progetto: str = PROGETTO) -> dict:
    parametri: dict[str, str] = {"projectKey": progetto}
    if pr is None:
        parametri["branch"] = "main"
    else:
        parametri["pullRequest"] = str(pr)
    risposta = requests.get(
        f"{BASE}/qualitygates/project_status", params=parametri, auth=(token, ""), timeout=30
    )
    if risposta.status_code == 404:
        return {}
    risposta.raise_for_status()
    return risposta.json()


def pr_nella_copia(token: str, numero: int, esegui=subprocess.run) -> int | None:
    """Numero della PR gemella nella copia pubblica della PR privata `numero`; None se la copia non l'ha analizzata."""
    from tools import controlli_pubblici, promozione_pubblica, sonar_copertura

    r = esegui(["gh", "pr", "view", str(int(numero)), "--json", "headRefName", "--jq", ".headRefName"],
               cwd=str(CASA), capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        return None
    try:
        gemella = controlli_pubblici.ramo_copia(r.stdout.strip())
        with sonar_copertura.su_progetto(promozione_pubblica.PROGETTO):
            elenco = sonar_copertura._chiedi(token, "project_pull_requests/list", project=sonar_copertura.PROGETTO)
    except (ValueError, sonar_copertura.CoperturaNonLetta):
        return None
    return next((int(p["key"]) for p in elenco.get("pullRequests", []) if p.get("branch") == gemella), None)


def stato_nella_copia(token: str, numero: int, esegui=subprocess.run) -> dict:
    """Gate della PR gemella nella copia pubblica; {} se la copia non l'ha analizzata."""
    from tools import promozione_pubblica

    trovata = pr_nella_copia(token, numero, esegui)
    return leggi_stato(token, trovata, promozione_pubblica.PROGETTO) if trovata else {}


def main_copia(numero: str) -> int:
    load_dotenv(CASA / ".env")
    try:
        stato = stato_nella_copia(os.getenv("SONAR_TOKEN", ""), int(numero))
    except (OSError, ValueError, subprocess.SubprocessError, requests.RequestException) as errore:
        print(f"Sonar della copia non raggiungibile: {errore}")
        return 1
    ok, testo = esito(stato, chiavi_ignorate(), copertura_bloccante())
    print(f"Sonar sulla copia pubblica della PR {numero}: {testo}")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["copia"] and len(argv) == 2:
        return main_copia(argv[1])
    if not argv or argv[0] not in ("main", "pr") or (argv[0] == "pr" and len(argv) < 2):
        print("Uso: python -m tools.sonar_gate_condizioni main | pr <numero>")
        return 1
    load_dotenv(CASA / ".env")
    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN mancante: non posso leggere il Quality Gate")
        return 1
    pr = int(argv[1]) if argv[0] == "pr" else None
    try:
        stato = leggi_stato(token, pr)
    except requests.RequestException as errore:
        print(f"Sonar non raggiungibile: {errore}")
        return 1
    ok, testo = esito(stato, chiavi_ignorate(), copertura_bloccante())
    dove = f"PR {pr}" if pr is not None else "main"
    print(f"Sonar su {dove}: {testo}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
