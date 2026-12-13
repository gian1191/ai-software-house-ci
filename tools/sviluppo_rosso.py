"""Sviluppo rosso: se l'ultimo giro finito della CI su sviluppo è fallito, mette in testa alla fila l'ordine di correzione.

Lo chiama la pulizia automatica ogni pochi minuti: nessun modello e nessuno che resta in ascolto.
Un solo ordine per ogni commit rosso, e mai un secondo mentre il primo è ancora da fare.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from tools import fila_prossimo, freno_generatori, ordine_da_eseguire, percorso_sicuro, untrusted, verde_ufficiale
from tools.percorsi_ordini import cartella_ordini

PREFISSO = "rilavora-sviluppo-"
PROGETTO = "gian1191_ai-software-house"
RIGHE_REGISTRO = 40


def _uscita(esegui, comando: list[str]) -> str:
    esito = esegui(comando)
    return (esito.stdout or "") if esito.returncode == 0 else ""


def _elenco(testo: str) -> list:
    try:
        dati = json.loads(testo or "[]")
    except ValueError:
        return []
    return dati if isinstance(dati, list) else []


def sorgente() -> tuple[list[str], str, str]:
    """Dove sta il verdetto vero: lo decide la fonte unica, verde_ufficiale."""
    return verde_ufficiale.sorgente()


def giro_rosso(esegui) -> dict | None:
    """L'ultimo giro di sviluppo, solo se è finito e fallito; con un giro più nuovo in corso si aspetta."""
    giri = [g for g in verde_ufficiale.giri_ci("sviluppo", esegui) if g.get("conclusion") != "cancelled"]
    if not giri or giri[0].get("status") != "completed" or giri[0].get("conclusion") != "failure":
        return None
    return giri[0]


def righe_errore(registro: str) -> list[str]:
    """Solo le righe d'errore riconosciute del registro, senza orari né nomi dei job: il resto non si copia mai."""
    errori = [r.rsplit("\t", 1)[-1].partition("Z ")[2] or r.rsplit("\t", 1)[-1] for r in registro.splitlines()]
    return [r for r in errori if r.startswith(("FAIL:", "ERROR:", "##[error]")) or "Error:" in r]


def segnale(registro: str, problemi: list[str]) -> str:
    """Il motivo del rosso: le righe d'errore del registro e le segnalazioni, senza orari né nomi dei job."""
    return "\n".join(righe_errore(registro) + problemi) or "nessun errore leggibile"


def richieste_nostre(testo: str) -> list[dict]:
    """Le richieste sviluppo → main aperte dalla copia stessa: quella di un'altra copia (K10) non conta."""
    return [r for r in _elenco(testo) if isinstance(r, dict) and r.get("isCrossRepository") is False
            and isinstance(r.get("number"), int)]


def gia_in_carico(sha: str, fila: str, stato: list[str]) -> bool:
    """Vero se per questo commit l'ordine c'è già, o se un'altra correzione di sviluppo è in fila o in corso."""
    if f"{PREFISSO}{sha}.txt" in fila:
        return True
    for riga in (r.strip() for r in fila.splitlines()):
        if not riga.startswith(PREFISSO):
            continue
        nome = fila_prossimo.nome_ordine(riga)
        sue = [r for r in stato if r.startswith(f"{nome}:")]
        in_corso = bool(sue) and " avviato " in sue[-1]
        if in_corso or ordine_da_eseguire.da_eseguire(nome, stato, fila_prossimo.TENTATIVI):
            return True
    return False


def leggi_token(radice: Path) -> str:
    token = os.getenv("SONAR_TOKEN", "")
    if token:
        return token
    try:
        righe = (radice / ".env").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for riga in righe:
        if riga.startswith("SONAR_TOKEN="):
            return riga.partition("=")[2].strip().strip("\"'")
    return ""


def segnalazioni(numero: int, token: str, apri=urllib.request.urlopen, progetto: str = PROGETTO) -> list[str]:
    """Le segnalazioni Sonar aperte della richiesta sviluppo verso main; lista vuota se Sonar non risponde."""
    parametri = urllib.parse.urlencode(
        {"componentKeys": progetto, "pullRequest": int(numero), "resolved": "false", "ps": 20})
    chiave = base64.b64encode(f"{token}:".encode()).decode()
    richiesta = urllib.request.Request(f"https://sonarcloud.io/api/issues/search?{parametri}",
                                       headers={"Authorization": f"Basic {chiave}"})
    try:
        with apri(richiesta, timeout=30) as risposta:
            trovate = json.load(risposta).get("issues", [])
    except (OSError, ValueError):
        return []
    return [f"{i.get('rule')} in {str(i.get('component', '')).partition(':')[2]} riga {i.get('line')}: {i.get('message')}"
            for i in trovate]


def testo_ordine(sha: str, registro: str, problemi: list[str], dove: str = "") -> str:
    """K10: del registro vanno nell'ordine solo le righe d'errore riconosciute, chiuse fra i segni dei dati."""
    righe = "\n".join(r[-300:] for r in righe_errore(registro)[-RIGHE_REGISTRO:]) or "nessun errore leggibile"
    coda = f"{untrusted.RULE}\n{untrusted.wrap(righe, 'log CI')}"
    elenco = "\n".join(problemi) or "nessuna segnalazione letta"
    return (f"SPIEGAZIONE SEMPLICE: il ramo sviluppo è rosso al commit {sha}{dove} e blocca il passaggio in main. "
            "Correggi la causa vera, partendo dal ramo sviluppo di adesso.\n\n"
            "PARTE TECNICA: modifica solo il file indicato dall'errore, aggiungi la prova in un file di test "
            "senza lasciare righe nuove scoperte (la copertura non deve peggiorare), e aggiorna la documentazione tecnica e la guida con un file nuovo ciascuna. Mai segnare un falso positivo.\n\n"
            f"SEGNALAZIONI SONAR:\n{elenco}\n\nULTIME RIGHE DEL CONTROLLO FALLITO:\n{coda}\n")


def passo(cwd: Path, esegui, apri=urllib.request.urlopen) -> list[str]:
    """Se sviluppo è rosso scrive l'ordine e lo mette in testa alla fila; ritorna le righe per il registro."""
    try:
        radice = percorso_sicuro.dentro(cwd)  # la cartella arriva dalla riga di comando
        cartella = percorso_sicuro.dentro(cartella_ordini(radice / "runs"), radice)
        fila = percorso_sicuro.dentro(cartella / "fila.txt", radice)
    except ValueError:
        return []
    if not fila.is_file():
        return []
    giri = [g for g in verde_ufficiale.giri_ci("sviluppo", esegui) if g.get("conclusion") != "cancelled"]
    if giri and giri[0].get("conclusion") == "success":
        freno_generatori.azzera(cartella, PREFISSO)
    giro = giro_rosso(esegui)
    if giro is None:
        return []
    sha = str(giro.get("headSha", ""))[:8]
    file_stato = cartella / "fila-stato.txt"
    stato = file_stato.read_text(encoding="utf-8").splitlines() if file_stato.is_file() else []
    if not sha.isalnum() or gia_in_carico(sha, fila.read_text(encoding="utf-8"), stato):
        return []
    deposito, _, progetto = sorgente()
    registro = _uscita(esegui, ["gh", "run", "view", str(int(giro["databaseId"])), *deposito, "--log-failed"])
    # gh non accetta «proprietario:ramo» in --head: la richiesta di un'altra copia si scarta con isCrossRepository
    richieste = richieste_nostre(_uscita(esegui, ["gh", "pr", "list", *deposito, "--head", "sviluppo", "--base", "main",
                                                  "--state", "open", "--json", "number,isCrossRepository"]))
    token = leggi_token(radice)
    problemi = segnalazioni(richieste[0]["number"], token, apri, progetto) if richieste and token else []
    nome = f"{PREFISSO}{sha}.txt"
    destinazione = percorso_sicuro.dentro(cartella / nome, radice)
    ordine = testo_ordine(sha, registro, problemi, " (commit della copia pubblica)" if deposito else "")
    if not freno_generatori.scrivi_ordine(cartella, destinazione.name, ordine, PREFISSO, segnale(registro, problemi)):
        return [f"Sviluppo rosso al commit {sha}: freno attivo, nessun nuovo ordine (vedi runs/avvisi)."]
    testo = fila.read_text(encoding="utf-8")  # riletta adesso: nel frattempo può essere cambiata
    fila.write_text(f"{nome}\n{testo}", encoding="utf-8")
    return [f"Sviluppo rosso al commit {sha}: messo in testa alla fila l'ordine {nome}."]
