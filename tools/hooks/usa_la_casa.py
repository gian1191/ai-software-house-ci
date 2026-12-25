#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Agent): il codice lo scrive la casa, i modelli non si cambiano; Agent chiede conferma."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

ESTENSIONI_CODICE = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".sh", ".bash", ".css",
                     ".html", ".htm")  # B57: confrontate in minuscolo
CARTELLE_ESCLUSE = ("tests", "tools/hooks", ".claude", "runs", "docs")
STRUMENTI_AGENTI = ("Agent", "Task")
# K95h: non è codice, ma da qui nasce il foglio dei progetti. Conta il nome, in ogni cartella e con ogni maiuscola.
FOGLIO_ESEMPIO = "house-config.example.json"
COME_CAMBIARLO = ("una sessione non lo cambia da sola. "
                  "Leggerlo si può. Se serve cambiarlo, chiedi prima il sì a Titolare: poi il nome va dichiarato in "
                  ".claude/collegamento-minimo.txt, con la data del suo sì, e tolto a lavoro finito.")
MOTIVO_ESEMPIO = "Da house-config.example.json la casa copia il foglio dei progetti nuovi: " + COME_CAMBIARLO
# K98a: nemmeno questi sono codice, ma diventano comandi che partono da soli: in ogni progetto nuovo, o sul Mac.
CARTELLA_MODELLI = "templates/progetto_nuovo"
FINALE_LAVORI = ".plist.esempio"
MOTIVO_MODELLI = "Da questo modello nascono le impostazioni di Claude o i controlli di ogni progetto nuovo: " + COME_CAMBIARLO
MOTIVO_LAVORI = "Da questo modello nasce un lavoro che il Mac lancia da solo: " + COME_CAMBIARLO


def _in_cartella(percorso, cartella):
    """Vero se `cartella` è una cartella intera del percorso (non un pezzo di nome)."""
    return f"/{cartella}/" in "/" + percorso.replace("\\", "/").lstrip("/")


def _dichiarato(percorso, dichiarato):
    normale = "/" + percorso.lstrip("/")
    voce = "/" + dichiarato.strip("/")
    return normale.endswith(voce) or (voce + "/") in normale


def _modello(percorso):
    """Il motivo per cui il file non si cambia, se è un modello protetto. `casefold` legge le lettere come il disco del Mac."""
    piatto = percorso.casefold()
    nome = os.path.basename(piatto)
    if nome == FOGLIO_ESEMPIO:
        return MOTIVO_ESEMPIO
    if _in_cartella(piatto, CARTELLA_MODELLI):
        return MOTIVO_MODELLI
    return MOTIVO_LAVORI if nome.endswith(FINALE_LAVORI) else None


def decidi(nome_strumento, percorso, dichiarati):
    if nome_strumento in STRUMENTI_AGENTI:
        return ("chiedi", "Stai per far lavorare altri agenti Claude: serve davvero? Il lavoro va dato alla software house, Claude solo per coordinare.")

    nome = os.path.basename(percorso)
    motivo = _modello(percorso)
    if motivo:
        return None if any(d and _dichiarato(percorso, d) for d in dichiarati) else ("blocca", motivo)
    if not percorso.lower().endswith(ESTENSIONI_CODICE) or nome.startswith("test_"):
        return None
    if any(_in_cartella(percorso, cartella) for cartella in CARTELLE_ESCLUSE):
        return None
    if any(d and _dichiarato(percorso, d) for d in dichiarati):
        return None
    return ("blocca", "Il codice lo scrive la software house: dai un ordine piccolo (start_house.py --sviluppo). A mano solo il collegamento minimo, e va dichiarato in .claude/collegamento-minimo.txt (un pezzo di percorso per riga).")


def _leggi_dichiarati(cwd):
    percorso = os.path.join(cwd, ".claude", "collegamento-minimo.txt")
    if not os.path.isfile(percorso):
        return []
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return [riga.strip() for riga in f if riga.strip() and not riga.strip().startswith("#")]
    except Exception:
        return []


def _radice_del_file(percorso):
    """B57: la radice git del file (non quella della sessione); vuoto se il file non sta in un repository."""
    cartella = os.path.dirname(percorso)
    while cartella and not os.path.isdir(cartella) and os.path.dirname(cartella) != cartella:
        cartella = os.path.dirname(cartella)  # la cartella del file nuovo può non esserci ancora
    return comune.git(cartella, "rev-parse", "--show-toplevel") if os.path.isdir(cartella) else ""


def _letture(percorso, cwd):
    """K98a: il nome com'è scritto, poi i file a cui può portare: con i collegamenti seguiti, com'è e ripulito (`~`, spazi e
    sbarre in fondo). `..` si legge in due modi: dopo aver seguito i collegamenti, come il disco, o prima, come molti programmi."""
    ripulito = os.path.expanduser(percorso.replace("\ufeff", "").strip())
    interi = [os.path.join(cwd, nome) for nome in (percorso, ripulito)]
    return dict.fromkeys([percorso, *(os.path.realpath(modo) for nome in interi for modo in (nome, os.path.normpath(nome)))])


def da_evento(evento):
    """La risposta della prima lettura che ferma: le letture oltre al nome com'è scritto possono solo fermare di più."""
    nome_strumento = evento.get("tool_name", "")
    percorso = comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path")
    cwd = evento.get("cwd") or "."
    try:
        letture = _letture(percorso, cwd) if percorso else [percorso]
        return next(filter(None, (_giudica(nome_strumento, lettura, cwd) for lettura in letture)), None)
    except ValueError:  # segni che nessun disco sa scrivere: gli altri programmi li cambiano, e il file potrebbe essere un altro
        return ("blocca", "Nel nome del file c'è un segno che non so leggere: riscrivilo con lettere normali.")


def _giudica(nome_strumento, percorso, cwd):
    radice = (percorso and os.path.isabs(percorso) and _radice_del_file(percorso)) \
        or comune.git(cwd, "rev-parse", "--show-toplevel") or cwd
    if percorso and os.path.isabs(percorso) and \
            os.path.commonpath([os.path.realpath(radice), os.path.realpath(percorso)]) != os.path.realpath(radice):
        return None
    dichiarati = _leggi_dichiarati(radice)
    return decidi(nome_strumento, percorso, dichiarati)


if __name__ == "__main__":
    comune.esegui(da_evento)
