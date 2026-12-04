"""Registro delle notifiche dell'ufficio (la campanella): quali sono da leggere e quali già lette.

Lo stato sta su un file JSON, quindi resiste al riavvio. Più sessioni (processi diversi) scrivono insieme:
per questo, oltre al lock del processo, si usa un lock su file (flock) accanto al registro.
"""
import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager

lock = threading.Lock()


@contextmanager
def _bloccato(percorso):
    """Un solo scrittore alla volta, anche tra processi diversi."""
    with lock:
        cartella = os.path.dirname(percorso)
        if cartella:
            os.makedirs(cartella, exist_ok=True)
        with open(f"{percorso}.lock", "w") as guardia:
            fcntl.flock(guardia, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(guardia, fcntl.LOCK_UN)

def aggiungi(percorso, tipo, titolo, testo, sessione=''):
    with _bloccato(percorso):
        notifica = {
            'id': f"{int(time.time() * 1000)}-{os.urandom(4).hex()}",
            'quando': time.strftime("%Y-%m-%d %H:%M:%S"),
            'tipo': tipo,
            'titolo': titolo,
            'testo': testo,
            'sessione': sessione,
            'letta': False
        }
        notifiche = []
        if os.path.exists(percorso):
            try:
                with open(percorso, 'r', encoding='utf-8') as f:
                    notifiche = json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                notifiche = []
        notifiche.insert(0, notifica)
        notifiche = notifiche[:200]
        dirname = os.path.dirname(percorso)
        if dirname:
            os.makedirs(dirname, exist_ok=True)
        temp_file = f"{percorso}.tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(notifiche, f, ensure_ascii=False, indent=2)
        os.rename(temp_file, percorso)
        return notifica

def lista(percorso, solo_non_lette=False):
    if not os.path.exists(percorso):
        return []
    try:
        with open(percorso, 'r', encoding='utf-8') as f:
            notifiche = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return []
    if solo_non_lette:
        notifiche = [n for n in notifiche if not n['letta']]
    return notifiche

def non_lette(percorso):
    notifiche = lista(percorso)
    return sum(1 for n in notifiche if not n['letta'])

def segna_letta(percorso, id):
    with _bloccato(percorso):
        notifiche = lista(percorso)
        for n in notifiche:
            if n['id'] == id:
                n['letta'] = True
                break
        else:
            return False
        temp_file = f"{percorso}.tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(notifiche, f, ensure_ascii=False, indent=2)
        os.rename(temp_file, percorso)
        return True

def segna_tutte(percorso):
    with _bloccato(percorso):
        notifiche = lista(percorso)
        contatore = sum(1 for n in notifiche if not n['letta'])
        for n in notifiche:
            n['letta'] = True
        temp_file = f"{percorso}.tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(notifiche, f, ensure_ascii=False, indent=2)
        os.rename(temp_file, percorso)
        return contatore


def risposta_elenco(percorso, massimo=50):
    return {
        "da_leggere": non_lette(percorso),
        "elenco": lista(percorso)[:massimo]
    }


def risposta_azione(percorso, azione, corpo):
    if azione == "letta":
        if isinstance(corpo, dict) and "id" in corpo and isinstance(corpo["id"], str):
            ok = segna_letta(percorso, corpo["id"])
            return {"ok": ok, "da_leggere": non_lette(percorso)}
        return {"ok": False, "errore": "richiesta non valida"}
    if azione == "tutte":
        segnate = segna_tutte(percorso)
        return {"ok": True, "segnate": segnate, "da_leggere": non_lette(percorso)}
    return {"ok": False, "errore": "richiesta non valida"}
