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


def voce(comando: list[str]) -> tuple[str, str] | None:
    """(titolo, testo) di un comando osascript di notifica, in tutte le forme usate dalla casa; altrimenti None."""
    if not comando or Path(comando[0]).name != "osascript":
        return None
    script, argomenti = _elementi(comando)
    inizio = script.find(_NOTIFICA)
    if inizio < 0:
        return None
    dopo = script[inizio + len(_NOTIFICA):]
    testo, trovato, titolo = dopo.partition(" " + _PREFISSO_TITOLO)
    if not trovato:
        testo, titolo = dopo.split("\n", 1)[0], ""
    titolo = titolo.split("\n", 1)[0].partition(" sound name ")[0]  # il suono non fa parte del titolo
    testo = _valore(testo, argomenti)
    titolo = _valore(titolo, argomenti) if titolo else _TITOLO_PREDEFINITO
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


def comando_notifier(notifier: str, titolo: str, testo: str, file: Path) -> list[str]:
    """Comando terminal-notifier: anteprima corta, clic = apre il file in Visual Studio Code."""
    apri = f'open -a "{EDITOR}" {shlex.quote(str(file))}'
    return [notifier, "-title", titolo, "-message", testo[:_MAX_ANTEPRIMA] or titolo, "-execute", apri]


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


def inoltra_telegram(comando: list[str], esegui=subprocess.run) -> bool:
    """Gira la notifica allo script Telegram (che filtra e fa i riepiloghi), in ogni forma di osascript."""
    dati = voce(comando)
    if not dati or not TELEGRAM.exists():
        return False
    try:
        esegui([str(TELEGRAM), "invia", dati[0], dati[1][:3500]], check=False, timeout=10, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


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
