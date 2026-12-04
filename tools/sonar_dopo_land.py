"""Dopo una pubblicazione su main: aspetta l'analisi di quel commit e legge il Quality Gate di main.

Uso: python -m tools.sonar_dopo_land <commit>
Esce con 1 se il Gate non è verde, se le righe duplicate sono salite (o Sonar non risponde), con 0 altrimenti."""
import os
import sys
import time

from dotenv import load_dotenv

from tools import sonar_duplicazione, sonar_gate_condizioni, sonar_main

ATTESA_MASSIMA = 600
PAUSA = 30


def aspetta_analisi(token: str, commit: str, attesa_massima: int = ATTESA_MASSIMA, pausa: int = PAUSA) -> bool:
    """Vero se Sonar ha analizzato proprio quel commit entro il tempo massimo."""
    fine = time.time() + attesa_massima
    while True:
        if sonar_main.analizzato(token, commit):
            return True
        if time.time() >= fine:
            return False
        time.sleep(pausa)


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not sonar_main.COMMIT_SHA_RE.match(argv[0]):
        print("Uso: python -m tools.sonar_dopo_land <commit completo di 40 caratteri>")
        return 2
    load_dotenv(sonar_main.CASA / ".env")
    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN mancante: non posso leggere Sonar.")
        return 1
    if not aspetta_analisi(token, argv[0]):
        print("Sonar non ha analizzato questo commit entro 10 minuti: non posso dire che sia verde.")
        return 1
    if sonar_gate_condizioni.main(["main"]) != 0:
        return 1
    return sonar_duplicazione.main(["controlla"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
