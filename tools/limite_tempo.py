"""Manda avanti un comando e lo ferma da solo (con i suoi figli) se supera un tempo massimo.

K55: un figlio può staccarsi dal gruppo del comando (`fork` + `setsid`) e `killpg` non lo raggiunge più.
Allo scadere, dopo `killpg`, si cercano i processi rimasti in due modi, che vanno uguali su Mac e Linux
senza programmi da installare:
- un segno unico messo nell'ambiente del comando (NOME_SEGNO): i figli lo ereditano anche se cambiano
  gruppo. Su Linux si legge /proc/<numero>/environ, sul Mac `ps -E` (l'ambiente dei propri processi);
- l'albero dei discendenti preso nel momento in cui il tempo scade (numero e padre, dallo stesso elenco): prende
  anche un figlio staccato che si è svuotato l'ambiente, finché chi l'ha acceso è vivo.
Si guardano solo i processi dello stesso utente. Quelli trovati si fermano (prima SIGTERM, poi SIGKILL);
se ne resta acceso anche uno solo si scrive «resta acceso un processo: <numero>» e si restituisce
CODICE_RESTA_ACCESO, che per chi chiama è rosso come CODICE_SCADUTO.
Un figlio che si svuota l'ambiente e il cui padre è già morto qui sfugge: su Linux la chiusura completa
arriva con il recinto dell'ordine O05 (`--die-with-parent`); sul Mac il recinto spegne alla fine chi
lavora nella cartella del lavoro (G37, tools/recinto.py).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

CODICE_SCADUTO = 124
CODICE_RESTA_ACCESO = 125  # tempo scaduto e un processo non si è lasciato fermare: rosso
NOME_SEGNO = "ASH_LIMITE_TEMPO_SEGNO"
SECONDI_DI_GARBO = 1.0  # dopo SIGTERM, quanto si aspetta prima di SIGKILL
PROC = Path("/proc")


def _elenco_ps() -> dict[int, tuple[int, str]]:
    """numero → (padre, comando e ambiente) dei processi dell'utente, da `ps -E` (Mac e BSD)."""
    argv = ["ps", "-E", "-x", "-ww", "-o", "pid=,ppid=,command="]
    uscita = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=True,
                            env={**os.environ, "LC_ALL": "C"}).stdout
    processi = {}
    for riga in uscita.splitlines():
        parti = riga.split(None, 2)
        if len(parti) >= 2 and parti[0].isdigit() and parti[1].isdigit():
            processi[int(parti[0])] = (int(parti[1]), parti[2] if len(parti) == 3 else "")
    return processi


def _elenco_proc(radice: Path = PROC) -> dict[int, tuple[int, str]]:
    """numero → (padre, comando e ambiente) dei processi di cui si legge l'ambiente in /proc (quelli dell'utente)."""
    processi = {}
    for cartella in radice.iterdir():
        if not cartella.name.isdigit():
            continue
        try:
            stato = (cartella / "stat").read_text()
            comando = (cartella / "cmdline").read_bytes()
            ambiente = (cartella / "environ").read_bytes()
        except OSError:  # finito nel frattempo, o di un altro utente
            continue
        campi = stato.rsplit(")", 1)[-1].split()
        if len(campi) >= 2 and campi[1].isdigit():
            testo = (comando + b"\0" + ambiente).decode("utf-8", "replace").replace("\0", " ")
            processi[int(cartella.name)] = (int(campi[1]), testo)
    return processi


def _processi(piattaforma: str = sys.platform) -> dict[int, tuple[int, str]]:
    """I processi dell'utente con il loro ambiente: /proc su Linux, `ps -E` altrove (Mac)."""
    if piattaforma.startswith("linux") and PROC.is_dir():
        return _elenco_proc(PROC)
    return _elenco_ps()


def _discendenti(radice: int, processi: dict[int, tuple[int, str]]) -> dict[int, str]:
    """I discendenti di `radice` (lei compresa) con il loro testo, seguendo i padri."""
    figli: dict[int, list[int]] = {}
    for numero, (padre, _) in processi.items():
        figli.setdefault(padre, []).append(numero)
    trovati, da_vedere = {}, [radice]
    while da_vedere:
        numero = da_vedere.pop()
        if numero in trovati:
            continue
        trovati[numero] = processi.get(numero, (0, ""))[1]
        da_vedere.extend(figli.get(numero, []))
    return trovati


def _rimasti(segno: str, discendenti: dict[int, str]) -> list[int]:
    """Chi è ancora acceso: ha il segno nell'ambiente, oppure era un discendente ed è ancora lo stesso processo."""
    marca = f"{NOME_SEGNO}={segno}"
    trovati = set()
    for numero, (_, testo) in _processi().items():
        if numero == os.getpid():
            continue
        if marca in testo or (numero in discendenti and _stesso(testo, discendenti[numero])):
            trovati.add(numero)
    return sorted(trovati)


def _stesso(testo_ora: str, testo_prima: str) -> bool:
    """Stesso processo di prima, e non un numero riusato da un altro: stesso comando e stesso ambiente.

    Si guarda tutto il testo, non solo il nome del programma: così non si ferma per sbaglio un altro
    processo dell'utente che ha preso lo stesso numero."""
    return bool(testo_prima) and testo_ora == testo_prima


def _manda(numeri: list[int], segnale: int) -> None:
    for numero in numeri:
        try:
            os.kill(numero, segnale)
        except (ProcessLookupError, PermissionError):
            pass


def _ferma_rimasti(segno: str, discendenti: dict[int, str]) -> list[int]:
    """Ferma chi è rimasto acceso dopo killpg; restituisce chi resta acceso lo stesso."""
    rimasti = _rimasti(segno, discendenti)
    if not rimasti:
        return []
    _manda(rimasti, signal.SIGTERM)
    fine = time.monotonic() + SECONDI_DI_GARBO
    while rimasti and time.monotonic() < fine:
        time.sleep(0.1)
        rimasti = _rimasti(segno, discendenti)
    _manda(rimasti, signal.SIGKILL)
    time.sleep(0.2)
    return _rimasti(segno, discendenti)


def esegui_con_limite(argv: list[str], secondi: int, env: dict | None = None) -> int:
    """Codice di uscita del comando, oppure CODICE_SCADUTO se supera i secondi indicati.

    Se allo scadere un processo del comando resta acceso anche dopo averlo fermato: CODICE_RESTA_ACCESO."""
    segno = uuid.uuid4().hex
    ambiente = {**(os.environ if env is None else env), NOME_SEGNO: segno}
    p = subprocess.Popen(argv, env=ambiente, start_new_session=True)
    try:
        return p.wait(timeout=secondi)
    except subprocess.TimeoutExpired:
        try:
            discendenti = _discendenti(p.pid, _processi())
        except (OSError, subprocess.SubprocessError):
            discendenti = {}  # senza l'elenco adesso, resta il segno nell'ambiente
        gruppo = os.getpgid(p.pid)
        os.killpg(gruppo, signal.SIGTERM)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(gruppo, signal.SIGKILL)
            p.wait()
        discendenti.pop(p.pid, None)  # il comando stesso è finito: il suo numero può tornare libero
        try:
            rimasti = _ferma_rimasti(segno, discendenti)
        except (OSError, subprocess.SubprocessError) as errore:
            print(f"Fermato dopo {secondi} secondi, ma non riesco a controllare se resta acceso un processo: "
                  f"{errore}", file=sys.stderr)
            return CODICE_RESTA_ACCESO
        if rimasti:
            print(f"resta acceso un processo: {', '.join(str(n) for n in rimasti)}", file=sys.stderr)
            return CODICE_RESTA_ACCESO
        print(f"Fermato dopo {secondi} secondi: tempo massimo superato", file=sys.stderr)
        return CODICE_SCADUTO
