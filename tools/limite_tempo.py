"""Manda avanti un comando e lo ferma da solo (con i suoi figli) se supera un tempo massimo.

K55: un figlio può staccarsi dal gruppo del comando (`fork` + `setsid`) e `killpg` non lo raggiunge più.
Si cercano i processi rimasti in due modi, che vanno uguali su Mac e Linux senza programmi da installare:
- un segno unico messo nell'ambiente del comando (NOME_SEGNO): i figli lo ereditano anche se cambiano
  gruppo. Su Linux si legge /proc/<numero>/environ, sul Mac `ps -E` (l'ambiente dei propri processi);
- l'albero dei discendenti, preso mentre il comando lavora (ogni INTERVALLO_ELENCO secondi) e allo scadere:
  chi è stato visto una volta resta nell'elenco con il suo testo (comando e ambiente), anche quando il padre
  muore (K99). Se poi cambia testo (per esempio si svuota l'ambiente) non si riconosce più come lo stesso
  processo e non si ferma: allo scadere diventa un dubbio, come chi non è mai stato visto.
Si guardano solo i processi dello stesso utente. Quelli trovati si fermano (prima SIGTERM, poi SIGKILL);
se ne resta acceso anche uno solo si scrive «resta acceso un processo: <numero>» e si restituisce
CODICE_RESTA_ACCESO, che per chi chiama è rosso come CODICE_SCADUTO.
K99: la ricerca si fa anche quando il comando finisce in tempo. Allo scadere, un processo nato durante il
lavoro (assente dall'elenco preso prima di lanciare) e rimasto senza padre è un dubbio: potrebbe essere un
pezzo del comando che si è tolto il segno prima di essere visto. Non si ferma (potrebbe essere di altri), ma
si dà CODICE_RESTA_ACCESO e mai CODICE_SCADUTO.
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
INTERVALLO_ELENCO = 2.0  # ogni quanti secondi, mentre il comando lavora, si aggiorna l'elenco dei suoi discendenti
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


def _aggiungi_discendenti(radice: int, processi: dict[int, tuple[int, str]], noti: dict[int, str]) -> None:
    """Mette in `noti` i discendenti di `radice` e quelli dei processi già noti ancora accesi (stesso testo).

    Così un nipote visto una volta resta nell'elenco anche se suo padre muore e lui passa al processo 1."""
    radici = [radice] + [n for n, testo in noti.items() if n in processi and _stesso(processi[n][1], testo)]
    for numero in radici:
        for figlio, testo in _discendenti(numero, processi).items():
            if figlio in processi:
                noti[figlio] = testo


def _aggiorna(radice: int, noti: dict[int, str]) -> bool:
    """Aggiorna l'elenco dei discendenti; False se l'elenco dei processi non si legge (es. `ps` vietato)."""
    try:
        _aggiungi_discendenti(radice, _processi(), noti)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def _aspetta(p: subprocess.Popen, secondi: int, noti: dict[int, str]) -> int:
    """Aspetta il comando fino a `secondi`, aggiornando intanto l'elenco dei discendenti; allo scadere TimeoutExpired."""
    fine = time.monotonic() + secondi
    leggi = True
    while True:
        resto = fine - time.monotonic()
        if resto <= 0:
            raise subprocess.TimeoutExpired(p.args, secondi)
        try:
            return p.wait(timeout=min(INTERVALLO_ELENCO, resto))
        except subprocess.TimeoutExpired:
            leggi = leggi and _aggiorna(p.pid, noti)


def _antenati(numero: int, processi: dict[int, tuple[int, str]]) -> set[int]:
    """I padri di `numero`, fino in cima (lui escluso)."""
    trovati: set[int] = set()
    while numero in processi and processi[numero][0] not in trovati:
        numero = processi[numero][0]
        trovati.add(numero)
    return trovati


def _orfani_nuovi(prima: dict[int, tuple[int, str]] | None) -> list[int]:
    """Processi dell'utente nati durante il lavoro e rimasti senza padre: adottati dal processo 1 o da un
    antenato di questo programma (su Linux può essere lui a raccogliere gli orfani). Senza l'elenco di prima
    non si può dire chi è nuovo: OSError.

    Non si scarta chi è già nell'elenco dei discendenti visti: se avesse ancora lo stesso testo l'avrebbe
    fermato `_ferma_rimasti`; se è ancora acceso con un testo diverso (si è tolto il segno dopo essere stato
    visto) è proprio un pezzo del comando che non si è riusciti a fermare."""
    if prima is None:
        raise OSError("manca l'elenco dei processi preso prima di lanciare il comando")
    adesso = _processi()
    io = os.getpid()
    adottivi = {1} | _antenati(io, adesso)
    return sorted(n for n, (padre, _) in adesso.items()
                  if n not in prima and n != io and padre in adottivi)


def _finito(codice: int, radice: int, segno: str, noti: dict[int, str]) -> int:
    """K99: il comando è finito in tempo, ma un pezzo staccato può essere ancora acceso: si cerca e si ferma."""
    noti.pop(radice, None)  # il comando stesso è finito: il suo numero può tornare libero
    try:
        trovati = _rimasti(segno, noti)
        rimasti = _ferma_rimasti(segno, noti) if trovati else []
    except (OSError, subprocess.SubprocessError) as errore:
        print(f"Non riesco a cercare i pezzi staccati rimasti accesi: {errore}", file=sys.stderr)
        return codice
    if rimasti:
        print(f"resta acceso un processo: {', '.join(str(n) for n in rimasti)}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    if trovati:
        print(f"Fermato un pezzo staccato rimasto acceso: {', '.join(str(n) for n in trovati)}", file=sys.stderr)
    return codice


def _scaduto(p: subprocess.Popen, secondi: int, segno: str, noti: dict[int, str],
             prima: dict[int, tuple[int, str]] | None) -> int:
    """Il tempo è scaduto: ferma il gruppo, poi chi è rimasto; dice CODICE_SCADUTO solo se non resta alcun dubbio."""
    _aggiorna(p.pid, noti)  # senza l'elenco adesso, restano quello preso prima e il segno nell'ambiente
    gruppo = os.getpgid(p.pid)
    os.killpg(gruppo, signal.SIGTERM)
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(gruppo, signal.SIGKILL)
        p.wait()
    noti.pop(p.pid, None)  # il comando stesso è finito: il suo numero può tornare libero
    try:
        rimasti = _ferma_rimasti(segno, noti)
        dubbi = [] if rimasti else _orfani_nuovi(prima)
    except (OSError, subprocess.SubprocessError) as errore:
        print(f"Fermato dopo {secondi} secondi, ma non riesco a controllare se resta acceso un processo: "
              f"{errore}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    if rimasti:
        print(f"resta acceso un processo: {', '.join(str(n) for n in rimasti)}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    if dubbi:
        print(f"Fermato dopo {secondi} secondi, ma non riesco a controllare se resta acceso un processo: "
              f"nati durante il lavoro e senza padre {', '.join(str(n) for n in dubbi)}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    print(f"Fermato dopo {secondi} secondi: tempo massimo superato", file=sys.stderr)
    return CODICE_SCADUTO


def esegui_con_limite(argv: list[str], secondi: int, env: dict | None = None) -> int:
    """Codice di uscita del comando, oppure CODICE_SCADUTO se supera i secondi indicati.

    Se un processo del comando resta acceso anche dopo averlo fermato, o allo scadere resta un dubbio:
    CODICE_RESTA_ACCESO."""
    segno = uuid.uuid4().hex
    ambiente = {**(os.environ if env is None else env), NOME_SEGNO: segno}
    try:
        prima = _processi()  # chi c'era già prima non è del comando
    except (OSError, subprocess.SubprocessError):
        prima = None
    p = subprocess.Popen(argv, env=ambiente, start_new_session=True)
    noti: dict[int, str] = {}
    try:
        codice = _aspetta(p, secondi, noti)
    except subprocess.TimeoutExpired:
        return _scaduto(p, secondi, segno, noti, prima)
    return _finito(codice, p.pid, segno, noti)
