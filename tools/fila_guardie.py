"""Guardie della fila: cosa fare di un ordine prima di lanciarlo.

Uso dalla fila (una riga, prima del lancio):
    python -m tools.fila_guardie <nome-ordine> <file-ordine> <fila-stato.txt>
Stampa «esegui» oppure «salta: <motivo>». Non chiama modelli.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

from tools import fila_scadenze, limite_claude, ordine_nomi_file, ordine_semplice, percorso_sicuro, spezza_dopo_bocciature

PERCORSO = re.compile(r"\b(?:tools|tests|templates|docs)/[\w./-]+\.\w+|\b[\w-]+\.py\b")
CARTELLA_ORDINI = Path("runs") / "cotti-ordini"


def ultimi_due_bocciati(righe_stato: list[str], adesso: datetime | None = None) -> list[str]:
    """Nomi degli ultimi due ordini finiti se sono entrambi «non approvato», altrimenti lista vuota.

    Il freno cade da solo se l'ultima bocciatura è più vecchia di fila_scadenze.SCADENZA_FRENO."""
    finiti = [r for r in righe_stato if ": finito" in r]
    if finiti and fila_scadenze.scaduta(finiti[-1], fila_scadenze.SCADENZA_FRENO, adesso, ": finito"):
        return []
    if len(finiti) >= 2 and all("non approvato" in r for r in finiti[-2:]):
        return list(dict.fromkeys(r.split(": finito", 1)[0] for r in finiti[-2:]))
    return []


def trova_ordine(nome: str, radice: Path) -> tuple[str, str]:
    """(percorso relativo senza .txt, testo) dell'ordine con questo nome in fila; vuoti se non c'è."""
    cartella = Path(radice) / CARTELLA_ORDINI
    for file in cartella.rglob("*.txt"):
        rel = file.relative_to(cartella).with_suffix("").as_posix()
        if rel.replace("/", "-") == nome:
            return rel, file.read_text(encoding="utf-8")
    return "", ""


def collegato_ai_bocciati(nome: str, testo: str, bocciati: list[str], radice: Path) -> str:
    """Perché l'ordine è legato ai bocciati (stessi file o dipendenza); stringa vuota se non lo è."""
    miei = set(PERCORSO.findall(testo))
    for bocciato in bocciati:
        if bocciato == nome:
            continue
        rel, testo_bocciato = trova_ordine(bocciato, radice)
        if not rel:
            continue
        if rel in testo:
            return f"dipende da {rel}, bocciato"
        comuni = sorted(miei & set(PERCORSO.findall(testo_bocciato)))
        if comuni:
            return f"tocca {', '.join(comuni)} come {rel}, bocciato"
    return ""


def decidi(nome: str, testo: str, righe_stato: list[str], radice: Path) -> str:
    """«esegui» oppure «salta: motivo»."""
    attiva, fine = limite_claude.pausa_attiva(radice / "runs", datetime.now())
    if attiva:
        return f"salta: casa in pausa, limite Claude fino alle {fine:%H:%M}"
    if frase := ordine_nomi_file.messaggio(testo):
        return "salta: " + frase + " Correggi con: python -m tools.ordine_nomi_file <file-ordine> --correggi"
    if frase := ordine_semplice.messaggio(testo):
        return "salta: " + frase
    if spezza_dopo_bocciature.azione(nome, righe_stato) == "spezza":
        return "salta: bocciato troppe volte, va spezzato"
    bocciati = ultimi_due_bocciati(righe_stato)
    if bocciati and (motivo := collegato_ai_bocciati(nome, testo, bocciati, radice)):
        return f"salta: freno serie, ultimi due ordini bocciati e questo {motivo}"
    return "esegui"


def main(argv: list[str]) -> int:
    nome = argv[1]
    file_ordine = percorso_sicuro.dentro(argv[2])
    stato = percorso_sicuro.dentro(argv[3])
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    print(decidi(nome, file_ordine.read_text(encoding="utf-8"), righe, Path.cwd()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
