"""La copertura non deve peggiorare: se in sviluppo crescono le righe nuove senza prova, mette in fila l'ordine.

Legge da Sonar la richiesta sviluppo verso main. La soglia scende quando la copertura migliora e un ordine
parte solo quando il numero supera la soglia: lo stesso buco non viene rimesso in fila all'infinito.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

from tools import copia_accesa, fila_prossimo, freno_generatori, percorso_sicuro, promozione_pubblica, sonar_copertura
from tools.percorsi_ordini import cartella_ordini

INDIRIZZO = "https://sonarcloud.io/api/measures/component_tree"
PROGETTO = "gian1191_ai-software-house"
PREFISSO = "copertura-calata-"


def _numero(componente: dict) -> int:
    for misura in componente.get("measures", []):
        periodi = misura.get("periods") or [misura.get("period") or {}]
        valore = str(periodi[0].get("value", "0"))
        return int(valore) if valore.isdigit() else 0
    return 0


def scoperte(numero: int, token: str, chiedi=requests.get, progetto: str = PROGETTO) -> dict[str, int] | None:
    """File con righe nuove senza prova e quante sono; None se Sonar non risponde (nel dubbio non si decide)."""
    parametri: dict[str, str | int] = {"component": progetto, "pullRequest": int(numero),
                                       "metricKeys": "new_uncovered_lines", "qualifiers": "FIL", "ps": 500}
    try:
        risposta = chiedi(INDIRIZZO, params=parametri, auth=(token, ""), timeout=30)
        risposta.raise_for_status()
        componenti = risposta.json()["components"]
    except (requests.RequestException, ValueError, KeyError):
        return None
    return {str(c.get("path")): n for c in componenti if (n := _numero(c)) > 0}


def leggi_soglia(file: Path) -> int:
    try:
        testo = file.read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    return int(testo) if testo.isdigit() else 0


def testo_ordine(file_scoperti: dict[str, int]) -> str:
    elenco = "\n".join(f"- {nome}: {quante} righe" for nome, quante in sorted(file_scoperti.items())[:4])
    return ("SPIEGAZIONE SEMPLICE: in sviluppo ci sono righe nuove che nessuna prova esegue, quindi la copertura "
            "è peggiorata. Aggiungi le prove che mancano.\n\n"
            "PARTE TECNICA: crea un solo file di prove nuovo nella cartella delle prove. Non modificare il codice, "
            "non togliere prove e non escludere file dalla copertura.\n\n"
            f"RIGHE SCOPERTE:\n{elenco}\n")


def _richiesta(radice: Path, token: str, esegui) -> tuple[str, str]:
    """(numero, progetto Sonar) della richiesta sviluppo verso main; numero vuoto se non si legge."""
    if copia_accesa.accesa(radice):  # il privato è fermo: vale la richiesta della copia pubblica
        try:
            with sonar_copertura.su_progetto(promozione_pubblica.PROGETTO):
                trovata = sonar_copertura.pr_sviluppo(token)
        except sonar_copertura.CoperturaNonLetta:
            trovata = None
        return (trovata[0] if trovata else ""), promozione_pubblica.PROGETTO
    esito = esegui(["gh", "pr", "list", "--head", "sviluppo", "--base", "main", "--state", "open",
                    "--json", "number", "--jq", ".[0].number"])
    return ((esito.stdout or "").strip() if esito.returncode == 0 else ""), PROGETTO


def _gia_in_correzione(fila: Path) -> bool:
    """Vero se in fila c'è già l'ordine automatico per le righe scoperte di sviluppo (copertura_pubblico_auto)."""
    return any(r.startswith("rilavora-copertura-sviluppo") for r in fila.read_text(encoding="utf-8").splitlines())


def passo(cwd: Path, esegui, chiedi=requests.get) -> list[str]:
    """Confronta le righe scoperte con la soglia; ritorna le righe per il registro."""
    try:
        radice = percorso_sicuro.dentro(cwd)  # la cartella arriva dalla riga di comando
        cartella = percorso_sicuro.dentro(cartella_ordini(radice / "runs"), radice)
        fila = percorso_sicuro.dentro(cartella / "fila.txt", radice)
        file_soglia = percorso_sicuro.dentro(cartella / "copertura-soglia.txt", radice)
    except ValueError:
        return []
    token = os.getenv("SONAR_TOKEN") or dotenv_values(radice / ".env").get("SONAR_TOKEN") or ""
    if not fila.is_file() or not token or _gia_in_correzione(fila):
        return []
    numero, progetto = _richiesta(radice, token, esegui)
    trovate = scoperte(int(numero), token, chiedi, progetto) if numero.isdigit() else None
    if trovate is None:
        return []
    totale, soglia = sum(trovate.values()), leggi_soglia(file_soglia)
    if totale <= soglia:
        if totale < soglia:
            file_soglia.write_text(f"{totale}\n", encoding="utf-8")
        return []
    nome = f"{PREFISSO}{time.strftime('%Y%m%d-%H%M%S')}.txt"
    destinazione = percorso_sicuro.dentro(cartella / nome, radice)
    if not freno_generatori.scrivi_ordine(cartella, destinazione.name, testo_ordine(trovate), PREFISSO,
                                          "\n".join(sorted(trovate))):
        return ["Copertura peggiorata: freno attivo, nessun nuovo ordine (vedi runs/avvisi)."]
    righe = fila.read_text(encoding="utf-8").splitlines()
    primo = next((i for i, r in enumerate(righe)
                  if r.strip() and not r.startswith(("#", "rilavora-"))), len(righe))
    righe.insert(primo, nome)
    fila.write_text("\n".join(righe) + "\n", encoding="utf-8")
    file_soglia.write_text(f"{totale}\n", encoding="utf-8")
    return [f"Copertura peggiorata ({soglia} -> {totale} righe scoperte): messo in fila {fila_prossimo.nome_ordine(nome)}."]
