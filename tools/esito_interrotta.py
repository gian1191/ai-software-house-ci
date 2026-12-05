"""Sessione interrotta: esito da scrivere nello stato della fila e sessione da riprendere (solo lettura del log)."""
from __future__ import annotations

import re
import sys

from tools import percorso_sicuro

INTERROTTO = re.compile(r"^⛔ Interrotto: (?P<motivo>[^\n]{1,300})$", re.MULTILINE)
RIPRENDI = re.compile(r"--thread-id (?P<id>[A-Za-z0-9][A-Za-z0-9-]{0,80})")
MOTIVO_MAX = 70
NON_PARTITO = re.compile(r"^(?P<segno>⏸️|✅) Ordine non partito: (?P<motivo>[^\n]{1,300})$", re.MULTILINE)


def riga_esito(testo_log: str) -> str:
    """«⛔ interrotta: motivo» o «non partito: motivo» secondo il log, altrimenti stringa vuota."""
    trovati = INTERROTTO.findall(testo_log or "")
    if not trovati:
        return riga_non_partito(testo_log)
    return "⛔ interrotta: " + trovati[-1].strip()[:MOTIVO_MAX]


def riga_non_partito(testo_log: str) -> str:
    """Un ordine mai partito si scrive come tale: «⏸️» aspetta senza consumare tentativi, «✅» era già fatto."""
    ultimo = None
    for ultimo in NON_PARTITO.finditer(testo_log or ""):
        pass
    if ultimo is None:
        return ""
    return f"{ultimo['segno']} non partito: {ultimo['motivo'].strip()[:MOTIVO_MAX]}"


def sessione_da_riprendere(testo_log: str) -> str:
    """Numero della sessione da riprendere se l'ultima interruzione lo indica, altrimenti stringa vuota."""
    ultima = None
    for ultima in INTERROTTO.finditer(testo_log or ""):
        pass
    if ultima is None:
        return ""
    dopo = (testo_log or "")[ultima.start():]
    trovato = RIPRENDI.search(dopo)
    return trovato.group("id") if trovato else ""


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("esito", "sessione"):
        return 2
    try:
        percorso = percorso_sicuro.dentro(argv[2])  # il log deve stare nella cartella di lavoro (Sonar S8707)
    except ValueError:
        return 1
    if not percorso.is_file():
        return 0
    testo = percorso.read_text(encoding="utf-8", errors="ignore")
    print(riga_esito(testo) if argv[1] == "esito" else sessione_da_riprendere(testo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
