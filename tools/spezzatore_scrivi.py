"""Controlla e scrive gli ordini piccoli proposti dal revisore forte."""

from __future__ import annotations

import json
import re
from pathlib import Path

from tools import percorso_sicuro

MASSIMO = 6000
NOME_VALIDO = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")


def controlla(ordini: object) -> list[str]:
    """Elenco dei difetti; vuoto se tutti gli ordini vanno bene."""
    if not isinstance(ordini, list) or not 2 <= len(ordini) <= 4:
        return ["servono da 2 a 4 ordini"]
    difetti = []
    for voce in ordini:
        nome = str(voce.get("nome", "")) if isinstance(voce, dict) else ""
        testo = str(voce.get("testo", "")) if isinstance(voce, dict) else ""
        if not NOME_VALIDO.fullmatch(nome):
            difetti.append(f"nome non valido: {nome!r}")
        if not testo.startswith("SPIEGAZIONE SEMPLICE:"):
            difetti.append(f"{nome}: manca la spiegazione semplice")
        if "FILE NUOVO:" not in testo:
            difetti.append(f"{nome}: nessun file nuovo")
        if "unittest" not in testo:
            difetti.append(f"{nome}: manca il criterio con unittest")
        if len(testo) > MASSIMO:
            difetti.append(f"{nome}: troppo lungo")
    return difetti


def estrai_json(risposta: str) -> str:
    """L'elenco JSON dentro la risposta: toglie le recinzioni ```json e le frasi prima e dopo (il modello spesso le aggiunge)."""
    testo = risposta.strip()
    inizio, fine = testo.find("["), testo.rfind("]")
    return testo[inizio:fine + 1] if 0 <= inizio < fine else testo


def scrivi(risposta: str, cartella: Path, gruppo: str) -> tuple[bool, list[str]]:
    """Scrive gli ordini in cartella/gruppo/<n>-<nome>.txt solo se tutti sono validi. Dà (riuscito, difetti o percorsi)."""
    if not risposta.strip():
        return False, ["nessuna risposta dal modello (vuota, scaduta o in errore)"]
    try:
        ordini = json.loads(estrai_json(risposta))
    except ValueError:
        return False, ["la risposta non è JSON"]
    difetti = controlla(ordini)
    if difetti or not NOME_VALIDO.fullmatch(gruppo):
        return False, difetti or ["gruppo non valido"]
    destinazione = percorso_sicuro.dentro(cartella / gruppo, cartella)
    destinazione.mkdir(parents=True, exist_ok=True)
    percorsi = []
    for numero, voce in enumerate(ordini, 1):
        file = percorso_sicuro.dentro(destinazione / f"{numero}-{voce['nome']}.txt", destinazione)
        file.write_text(voce["testo"], encoding="utf-8")
        percorsi.append(f"{gruppo}/{file.name}")
    return True, percorsi


def accoda(fila: Path, percorsi: list[str]) -> None:
    """Mette in cima alla fila (prima del primo ordine attivo) gli ordini, con scrittura atomica. Il primo parte subito, gli altri aspettano il precedente."""
    fila = percorso_sicuro.dentro(fila, fila.parent)
    righe = fila.read_text(encoding="utf-8").splitlines()
    nuove = [percorso if posizione == 0 else f"# {percorso} (IN ATTESA: dopo {percorsi[posizione - 1]} in main; poi togliere il #)"
             for posizione, percorso in enumerate(percorsi)]
    cima = next((i for i, riga in enumerate(righe) if riga.strip() and not riga.lstrip().startswith("#")), len(righe))
    righe[cima:cima] = nuove
    temporaneo = fila.with_suffix(".tmp")
    with open(temporaneo, "w", encoding="utf-8") as uscita:
        uscita.write("\n".join(righe) + "\n")
    temporaneo.replace(fila)
