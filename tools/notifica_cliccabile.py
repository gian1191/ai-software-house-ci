"""Notifiche del Mac con il testo completo: un clic sulla notifica apre il messaggio in Visual Studio Code.

Con `osascript` il clic su «Mostra» apriva Script Editor vuoto. Qui il messaggio intero si scrive in un file di testo
(uno per notifica, in ~/.house-notify/notifiche/, quelli oltre 7 giorni si cancellano) e la notifica parte con
`terminal-notifier -execute 'open -a "Visual Studio Code" <file>'`. Se terminal-notifier non è installato non cambia
niente: resta il vecchio avviso osascript (comando per installarlo: `brew install terminal-notifier`).

Solo libreria standard, nessun import del repo: lo stesso file serve agli script fuori dal repo (~/.house-notify/),
da riga di comando: `python3 notifica_cliccabile.py osascript -e '...'` (esce con 3 se non può farlo).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CARTELLA = Path.home() / ".house-notify" / "notifiche"
GIORNI = 7
EDITOR = "Visual Studio Code"
NON_DISPONIBILE = 3
_TITOLO_PREDEFINITO = "Casa"
_NOTIFICA = "display " "notification "  # spezzata: la regola dei mittenti cerca la frase intera
_PREFISSO_TITOLO = "with title "
_MAX_ANTEPRIMA = 200
_ULTIMA_RIGA = "Tu:"  # l'ultima riga di un avviso già semplice: cosa deve fare Titolare
_LETTORE = json.JSONDecoder(strict=False)  # legge una frase tra virgolette e dice dove finisce (a capo compresi)
# I lavori programmati partono con un PATH corto: qui Homebrew mette terminal-notifier (su Linux non esistono)
PERCORSI_FISSI = ("/opt/homebrew/bin/terminal-notifier", "/usr/local/bin/terminal-notifier")


def _elementi(comando: list[str]) -> tuple[str, list[str]]:
    """(script, argomenti): le parti dopo `-e` formano lo script, il resto sono gli argomenti di `on run argv`."""
    script: list[str] = []
    argomenti: list[str] = []
    voci = iter(comando[1:])
    for voce in voci:
        if voce == "-e":
            script.append(next(voci, ""))
        else:
            argomenti.append(voce)
    return "\n".join(script), argomenti


def _valore(testo: str, argomenti: list[str]) -> str:
    """Valore di un pezzo di script: `(item N of argv)` o una stringa tra virgolette."""
    testo = testo.strip()
    if testo.startswith("(item ") and " of argv)" in testo:
        numero = testo[len("(item "):].split(" ", 1)[0]
        indice = int(numero) - 1 if numero.isdigit() else -1
        return argomenti[indice] if 0 <= indice < len(argomenti) else ""
    try:
        letto = json.loads(testo)
    except ValueError:
        return testo.strip('"')
    return letto if isinstance(letto, str) else testo


def _pezzo(testo: str, argomenti: list[str]) -> tuple[str, str] | None:
    """(valore, quello che resta) di una frase tra virgolette o di `(item N of argv)`; None se non si capisce dove finisce.

    La frase finisce alla SUA virgoletta: così un avviso può contenere «with title» senza essere tagliato lì."""
    testo = testo.lstrip(" ")
    if testo.startswith("(item "):
        numero, chiusa, resto = testo.partition(" of argv)")
        return (_valore(numero + chiusa, argomenti), resto) if chiusa else None
    if not testo.startswith('"'):
        return None
    try:
        letto, fine = _LETTORE.raw_decode(testo)
    except ValueError:
        return None
    return letto, testo[fine:]


def _titolo_e_testo(dopo: str, argomenti: list[str]) -> tuple[str, str]:
    """(titolo, testo) di quello che segue il comando di notifica; il titolo è vuoto se non c'è."""
    letto = _pezzo(dopo, argomenti)
    resto = letto[1].split("\n", 1)[0].strip(" ") if letto else ""
    if letto and (not resto or resto.startswith((_PREFISSO_TITOLO, "sound name ", "subtitle "))):
        prima, trovato, titolo = resto.partition(_PREFISSO_TITOLO)
        testo = letto[0]
    else:  # frase scritta senza virgolette, o con virgolette rotte dentro: il titolo è l'ultimo
        prima, trovato, titolo = dopo.rpartition(" " + _PREFISSO_TITOLO)
        testo = _valore(prima if trovato else dopo.split("\n", 1)[0], argomenti)
    if not trovato:
        return "", testo
    if capito := _pezzo(titolo, argomenti):
        return capito[0], testo
    return _valore(titolo.split("\n", 1)[0].partition(" sound name ")[0], argomenti), testo  # il suono non è titolo


def voce(comando: list[str]) -> tuple[str, str] | None:
    """(titolo, testo) di un comando osascript di notifica, in tutte le forme usate dalla casa; altrimenti None."""
    if not comando or Path(comando[0]).name != "osascript":
        return None
    script, argomenti = _elementi(comando)
    inizio = script.find(_NOTIFICA)
    if inizio < 0:
        return None
    titolo, testo = _titolo_e_testo(script[inizio + len(_NOTIFICA):], argomenti)
    return (titolo or _TITOLO_PREDEFINITO), testo


def pulisci(cartella: Path | None = None, adesso: float | None = None, giorni: int = GIORNI) -> int:
    """Cancella i file di notifica più vecchi di `giorni`; restituisce quanti ne ha tolti."""
    cartella = cartella or CARTELLA
    limite = (adesso if adesso is not None else time.time()) - giorni * 86400
    tolti = 0
    for file in cartella.glob("*.txt") if cartella.is_dir() else ():
        try:
            if file.stat().st_mtime < limite:
                file.unlink()
                tolti += 1
        except OSError:
            continue
    return tolti


def scrivi(titolo: str, testo: str, cartella: Path | None = None, adesso: datetime | None = None) -> Path:
    """Scrive il messaggio completo in un file nuovo (uno per notifica) e toglie quelli vecchi."""
    adesso = adesso or datetime.now()
    cartella = cartella or CARTELLA
    cartella.mkdir(parents=True, exist_ok=True)
    pulisci(cartella, adesso.timestamp())
    sigla = re.sub(r"[^a-z0-9]+", "-", titolo.lower()).strip("-")[:30] or "notifica"
    base = f"{adesso:%Y%m%d-%H%M%S}-{sigla}"
    file, n = cartella / f"{base}.txt", 1
    while file.exists():
        n += 1
        file = cartella / f"{base}-{n}.txt"
    file.write_text(f"{titolo}\n{adesso:%d/%m/%Y %H:%M:%S}\n\n{testo}\n", encoding="utf-8")
    return file


def _anteprima(testo: str) -> str:
    """I primi caratteri del testo; se è lungo resta comunque l'ultima riga «Tu: …», che dice cosa fare."""
    if len(testo) <= _MAX_ANTEPRIMA:
        return testo
    ultima = testo.rstrip().rpartition("\n")[2]
    spazio = _MAX_ANTEPRIMA - len(ultima) - 2
    if not ultima.startswith(_ULTIMA_RIGA) or spazio < _MAX_ANTEPRIMA // 4:
        return testo[:_MAX_ANTEPRIMA]
    return f"{testo[:spazio].rstrip()}…\n{ultima}"


def comando_notifier(notifier: str, titolo: str, testo: str, file: Path) -> list[str]:
    """Comando terminal-notifier: anteprima corta, clic = apre il file in Visual Studio Code."""
    apri = f'open -a "{EDITOR}" {shlex.quote(str(file))}'
    return [notifier, "-title", titolo, "-message", _anteprima(testo) or titolo, "-execute", apri]


def _nei_posti_fissi(percorsi: tuple[str, ...]) -> str | None:
    return next((p for p in percorsi if Path(p).is_file() and os.access(p, os.X_OK)), None)


def sostituisci(comando: list[str], cartella: Path | None = None, adesso: datetime | None = None,
                notifier: str | None = None, fissi: tuple[str, ...] | None = None) -> list[str] | None:
    """Il comando terminal-notifier al posto di un osascript di notifica; None se non si può (resta il vecchio)."""
    notifier = notifier or shutil.which("terminal-notifier") or _nei_posti_fissi(PERCORSI_FISSI if fissi is None else fissi)
    dati = voce(comando)
    if not notifier or not dati:
        return None
    try:
        file = scrivi(*dati, cartella=cartella, adesso=adesso)
    except OSError:
        return None
    return comando_notifier(notifier, dati[0], dati[1], file)


TELEGRAM = Path.home() / ".house-notify" / "telegram_notifica.py"


def riuscito(esito) -> bool:
    """Vero se un programma lanciato è finito bene (o è partito e non lo si aspetta): solo un numero diverso da 0 è un no."""
    codice = getattr(esito, "returncode", 0)
    return not (isinstance(codice, int) and codice != 0)


def inoltra_telegram(comando: list[str], esegui=subprocess.run) -> bool:
    """Gira la notifica allo script Telegram (che filtra e fa i riepiloghi), in ogni forma di osascript.
    Vero solo se lo script dice che è andata bene."""
    dati = voce(comando)
    if not dati or not TELEGRAM.exists():
        return False
    try:
        return riuscito(esegui([str(TELEGRAM), "invia", dati[0], dati[1][:3500]], check=False, timeout=10, capture_output=True))
    except (OSError, subprocess.SubprocessError):
        return False


def principale(argomenti: list[str], esegui=subprocess.run) -> int:
    """Da riga di comando (per gli script fuori dal repo): invia con terminal-notifier o esce con 3.

    Con `--telegram` come primo argomento gira soltanto la notifica a Telegram (esce 0 se l'ha girata)."""
    if argomenti[:1] == ["--telegram"]:
        return 0 if inoltra_telegram(argomenti[1:], esegui) else NON_DISPONIBILE
    nuovo = sostituisci(argomenti)
    if not nuovo:
        return NON_DISPONIBILE
    try:
        esegui(nuovo, check=False, timeout=30, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return NON_DISPONIBILE
    return 0


if __name__ == "__main__":
    sys.exit(principale(sys.argv[1:]))
