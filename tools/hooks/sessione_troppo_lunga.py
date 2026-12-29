#!/usr/bin/env python3
"""Hook UserPromptSubmit e PreToolUse (attese): ferma le conversazioni che costano troppo.

Ogni chiamata a Claude rilegge tutto il contesto: un contesto di 500k token riletto 300 volte
fa 150 milioni. Per questo conta il contesto attuale, non solo il totale:
- UserPromptSubmit: blocca se il totale supera SOGLIA_TOKEN o il contesto supera SOGLIA_CONTESTO;
  prima ancora, oltre AVVISO_TOKEN o AVVISO_CONTESTO, AVVISA Claude (senza bloccare) di scrivere un biglietto
  di consegna corto, salvare il lavoro e chiudere, così una sessione nuova riparte dal biglietto;
- PreToolUse su Monitor, ScheduleWakeup, CronCreate: con un contesto oltre SOGLIA_CONTESTO
  non si resta in ascolto (ogni risveglio rileggerebbe tutto).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


SOGLIA_TOKEN = 50_000_000
SOGLIA_CONTESTO = 200_000
AVVISO_TOKEN = 20_000_000
AVVISO_CONTESTO = 120_000
BIGLIETTI_CLOUD = "/mnt/project-files/riordino-ux/biglietti"
ATTESE = ("Monitor", "ScheduleWakeup", "CronCreate")
CODA_BYTES = 512 * 1024
MOTIVO_ATTESA = ("Contesto troppo grande per restare in ascolto: ogni risveglio lo rilegge tutto. "
                 "Scrivi in un file lo stato e cosa controllare, poi chiudi: l'esito lo controlla una "
                 "sessione nuova o lo script.")


def somma_token(righe):
    """Somma input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens."""
    totale = 0
    for riga in righe:
        if not riga:
            continue
        try:
            dati = json.loads(riga)
        except json.JSONDecodeError:
            continue
        if not isinstance(dati, dict):
            continue
        message = dati.get("message")
        usage = message.get("usage") if isinstance(message, dict) else dati.get("usage")
        if not isinstance(usage, dict):
            continue
        for campo in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            valore = usage.get(campo)
            if isinstance(valore, int):
                totale += valore
    return totale


def contesto_attuale(righe):
    """Token del contesto nell'ultima chiamata: quanto rilegge ogni nuova chiamata."""
    for riga in reversed(righe):
        if not riga:
            continue
        try:
            dati = json.loads(riga)
        except json.JSONDecodeError:
            continue
        if not isinstance(dati, dict):
            continue
        message = dati.get("message")
        usage = message.get("usage") if isinstance(message, dict) else dati.get("usage")
        if isinstance(usage, dict):
            return sum(usage.get(c) or 0 for c in
                       ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
                       if isinstance(usage.get(c), int))
    return 0


def _coda(percorso):
    with open(percorso, "rb") as f:
        dimensione = f.seek(0, os.SEEK_END)
        f.seek(max(0, dimensione - CODA_BYTES))
        return f.read().decode("utf-8", errors="replace").splitlines()


def eccezione_attiva(cwd):
    """True se esiste .claude/sessione-lunga-ok.txt nella radice git della cwd."""
    radice = comune.git(cwd, "rev-parse", "--show-toplevel")
    if not radice:
        return False
    percorso = Path(radice) / ".claude" / "sessione-lunga-ok.txt"
    return percorso.exists()


def decidi(totale_token, eccezione, soglia=SOGLIA_TOKEN, contesto=0):
    """Ritorna None se passa, ('blocca', motivo) se supera una soglia senza eccezione."""
    if eccezione:
        return None
    if totale_token > soglia or contesto > SOGLIA_CONTESTO:
        return (
            "blocca",
            "Questa sessione costa troppo perché rilegge tutta la storia. "
            "Salva lo stato in un file e apri una sessione nuova."
        )
    return None


def cartella_biglietti(cwd):
    """Dove scrivere il biglietto: la cartella condivisa del progetto nel cloud, sennò work/biglietti della casa."""
    if os.path.isdir(BIGLIETTI_CLOUD):
        return BIGLIETTI_CLOUD
    comune_git = comune.git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if comune_git:
        return str(Path(comune_git.strip()).parent / "work" / "biglietti")
    return "work/biglietti nella cartella della casa"


def testo_consegna(cartella):
    return ("Avviso di risparmio (sessione_troppo_lunga): questa sessione è lunga e ogni passo rilegge tutta la "
            "storia. Prima fai quello che ti è stato appena chiesto. Poi, al primo punto tranquillo, senza lasciare "
            "a metà una prova o un salvataggio: "
            f"1) scrivi un biglietto di consegna CORTO (al massimo 40 righe; schema: `git show origin/cervello:biglietti/biglietto-modello.md`) "
            f"in {cartella}/<sigla o tema>-AAAA-MM-GG-HHMM.md, mai chiavi o parole private; "
            "2) salva il lavoro (commit e push del ramo) e le note che servono; "
            "3) nell'ultimo messaggio scrivi il percorso del biglietto e chiedi di ripartire da una sessione nuova "
            "che legge solo quel biglietto; poi fermati. Se il biglietto c'è già, aggiornalo e chiudi.")


def decidi_avviso(totale_token, contesto, eccezione, cwd):
    """('consegna', testo) se la sessione è lunga ma non ancora da bloccare."""
    if eccezione or (totale_token <= AVVISO_TOKEN and contesto <= AVVISO_CONTESTO):
        return None
    return ("consegna", testo_consegna(cartella_biglietti(cwd)))


def decidi_attesa(contesto, eccezione):
    if eccezione or contesto <= SOGLIA_CONTESTO:
        return None
    return ("blocca", MOTIVO_ATTESA)


def da_evento(evento):
    transcript_path = evento.get("transcript_path")
    if not transcript_path:
        return None
    cwd = evento.get("cwd")
    if evento.get("hook_event_name") == "PreToolUse":
        if evento.get("tool_name") not in ATTESE:
            return None
        try:
            contesto = contesto_attuale(_coda(transcript_path))
        except Exception:
            return None
        return decidi_attesa(contesto, eccezione_attiva(cwd) if contesto > SOGLIA_CONTESTO else False)
    if evento.get("hook_event_name") != "UserPromptSubmit":
        return None
    try:
        with open(transcript_path, "r", encoding="utf-8") as f:
            righe = f.readlines()
    except Exception:
        return None
    totale = somma_token(righe)
    eccezione = eccezione_attiva(cwd)
    contesto = contesto_attuale(righe)
    risultato = decidi(totale, eccezione, contesto=contesto)
    if risultato:
        return ("blocca", risultato[1])
    return decidi_avviso(totale, contesto, eccezione, cwd)


if __name__ == "__main__":
    comune.esegui(da_evento)
