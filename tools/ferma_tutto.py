"""L'interruttore di emergenza (O15): un comando solo che ferma tutta la casa, e la tiene ferma finché Titolare non la riaccende.

Uso, anche quando l'ufficio non risponde (dalla cartella della casa):
    python -m tools.ferma_tutto ferma                             spegne la casa e ferma i lavori in corso
    python -m tools.ferma_tutto stato                             dice se la casa è accesa (uscita 0) o ferma (uscita 1)
    python -m tools.ferma_tutto riaccendi --conferma RIACCENDI    la riaccende: senza la conferma non funziona

L'interruttore è un file solo, `runs/ferma-tutto.txt`, fuori da git. Se non c'è, la casa è accesa (mai usato); se c'è, è
accesa solo quando dice «acceso». Un file vuoto, rovinato o che non si legge vale «fermo».
Lo leggono: la fila (fila_prossimo), i rilanci (rilancio), la porta delle issue (porta_issue), l'avvio delle sessioni
(start_house), la promozione (promuovi, promozione_giro) e la pubblicazione (session_sync.sh, land_automatico,
rami_locali_pubblica.sh, unioni_automatiche.sh). Sta sopra gli altri interruttori e non li tocca.

Spegnere scrive PRIMA il file e poi ferma i lavori: così niente può ripartire nel mezzo. Si fermano le sessioni della casa
(`AVVII`) con tutti i programmi partiti da loro, prima con garbo e poi per forza, con gli attrezzi di limite_tempo.
Non si cancella niente: i lavori salvati restano dove sono. Uguale su Mac e su Linux.
"""
from __future__ import annotations

import os
import re
import signal
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from tools import limite_tempo, notifica_esito

FILE = "ferma-tutto.txt"
ACCESO, SPENTO = "acceso", "spento"
CONFERMA = "RIACCENDI"
SECONDI_DI_GARBO = 3.0  # dopo la richiesta gentile, quanto si aspetta prima di fermare per forza
SECONDI_DI_FORZA = 2.0  # dopo la forza, quanto si aspetta che spariscano davvero
AVVII = ("start_house.py", "orchestrator.py")  # i programmi con cui parte una sessione della casa
_PYTHON = re.compile(r"python[\d.]*", re.IGNORECASE)
_MOMENTO = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")

_QUI = Path(__file__).resolve().parents[1]
RUNS = (_QUI.parent.parent if _QUI.parent.name == "work" else _QUI) / "runs"  # la casa, non la cartella di un lavoro


def _testo(runs: Path) -> str | None:
    """Quello che dice l'interruttore; None se il file non c'è. Solleva OSError o ValueError se c'è ma non si legge."""
    foglio = Path(runs) / FILE
    try:
        return foglio.read_text(encoding="utf-8")
    except FileNotFoundError:
        if foglio.is_symlink():  # un collegamento verso il niente: il file c'è, ma è rovinato
            raise
        return None


def ferma(runs: Path = RUNS) -> bool:
    """True se la casa deve stare ferma."""
    try:
        testo = _testo(runs)
    except (OSError, ValueError):
        return True
    return testo is not None and testo.strip().lower() != ACCESO


def da_quando(runs: Path = RUNS) -> str:
    """Quando è stata fermata («2026-12-31 02:10:00»), vuoto se la casa è accesa o se non si sa."""
    if not ferma(runs):
        return ""
    try:
        trovato = _MOMENTO.search(_testo(runs) or "")
    except (OSError, ValueError):
        return ""
    return trovato.group(0) if trovato else ""


def motivo(runs: Path = RUNS) -> str:
    """Perché adesso non deve partire niente, in una frase; vuoto se la casa è accesa."""
    if not ferma(runs):
        return ""
    quando = da_quando(runs)
    return f"casa ferma dalle {quando[11:16]} del {quando[8:10]}/{quando[5:7]}: riparte quando la riaccendi" if quando \
        else "casa ferma: l'interruttore di emergenza è spento o non si legge"


def _scrivi(runs: Path, testo: str) -> None:
    """Scrive tutto o niente. Se il posto del file è occupato da altro (una cartella), l'errore arriva a chi chiama."""
    foglio = Path(runs) / FILE
    foglio.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = foglio.with_name(f"{FILE}.{os.getpid()}.tmp")
    provvisorio.write_text(testo, encoding="utf-8")
    provvisorio.replace(foglio)


# --- fermare i lavori in corso ----------------------------------------------------------------------------------------

def _e_della_casa(testo: str) -> bool:
    """True per `python … start_house.py …`: il programma è Python e il primo argomento che non è un'opzione è l'avvio."""
    parole = testo.split()
    if not parole or not _PYTHON.fullmatch(os.path.basename(parole[0])):
        return False
    primo = next((parola for parola in parole[1:] if not parola.startswith("-")), "")
    return os.path.basename(primo) in AVVII


def _accesi(noti: dict[int, str], elenco: Callable[[], dict[int, tuple[int, str]]]) -> list[int]:
    """I processi della casa ancora accesi. `noti` si allarga con quelli nati nel frattempo."""
    processi = elenco()
    for numero, (_, testo) in processi.items():
        if _e_della_casa(testo):
            limite_tempo._aggiungi_discendenti(numero, processi, noti)
    intoccabili = {os.getpid(), *limite_tempo._antenati(os.getpid(), processi)}
    return sorted(n for n, testo in noti.items()
                  if n not in intoccabili and n in processi and limite_tempo._stesso(processi[n][1], testo))


def _aspetta(noti: dict[int, str], elenco: Callable, secondi: float) -> list[int]:
    fine = time.monotonic() + secondi
    while (rimasti := _accesi(noti, elenco)) and time.monotonic() < fine:
        time.sleep(0.1)
    return rimasti


def ferma_i_lavori(elenco: Callable[[], dict[int, tuple[int, str]]] = limite_tempo._processi) -> tuple[int, int]:
    """Ferma le sessioni della casa in corso: (quanti programmi ha trovato, quanti sono rimasti accesi lo stesso)."""
    noti: dict[int, str] = {}
    accesi = _accesi(noti, elenco)
    if not accesi:
        return 0, 0
    limite_tempo._manda(accesi, signal.SIGTERM)
    rimasti = _aspetta(noti, elenco, SECONDI_DI_GARBO)
    if rimasti:
        limite_tempo._manda(rimasti, signal.SIGKILL)
        rimasti = _aspetta(noti, elenco, SECONDI_DI_FORZA)
    return len(noti), len(rimasti)


# --- spegnere e riaccendere -------------------------------------------------------------------------------------------

def spegni(runs: Path = RUNS, elenco: Callable = limite_tempo._processi, avvisa: Callable = notifica_esito.manda,
           adesso: datetime | None = None) -> dict:
    """Ferma la casa. Premuto due volte non fa danni: resta l'ora della prima volta e si rifermano i lavori."""
    gia_ferma = bool(da_quando(runs))
    try:
        if not gia_ferma:
            _scrivi(runs, f"{SPENTO}\n{adesso or datetime.now():%Y-%m-%d %H:%M:%S}\n")
        scritto = True
    except OSError:
        scritto = ferma(runs)  # rovinato vale «fermo»: va bene lo stesso
    trovati, rimasti = ferma_i_lavori(elenco)
    if not scritto:
        testo = "Non riesco a scrivere l'interruttore: ho fermato i lavori in corso, ma la casa può ripartire."
    elif rimasti:
        testo = f"Casa ferma, ma {rimasti} programmi non si sono spenti: riprova tra poco."
    else:
        testo = "Casa ferma. " + ("I lavori in corso si sono fermati e i loro file sono al sicuro." if trovati
                                  else "Non c'erano lavori in corso.")
    if not gia_ferma or rimasti:
        avvisa("Casa ferma" if scritto else "Casa NON ferma", testo)
    return {"ok": scritto and not rimasti, "testo": testo, **stato(runs)}


def riaccendi(conferma: object, runs: Path = RUNS, avvisa: Callable = notifica_esito.manda) -> dict:
    """Riaccende la casa, solo con la parola di conferma. Non fa ripartire niente da sé: la fila riprende al suo giro."""
    if conferma != CONFERMA:
        return {"ok": False, "testo": "Per riaccendere la casa serve la conferma.", **stato(runs)}
    if not ferma(runs):
        return {"ok": True, "testo": "La casa è già accesa.", **stato(runs)}
    try:
        _scrivi(runs, f"{ACCESO}\n")
    except OSError:
        return {"ok": False, "testo": "Non riesco a scrivere l'interruttore: la casa resta ferma.", **stato(runs)}
    avvisa("Casa riaccesa", "La casa riprende a lavorare da dove era rimasta.")
    return {"ok": True, "testo": "Casa riaccesa.", **stato(runs)}


def stato(runs: Path = RUNS) -> dict:
    """Quello che serve all'ufficio per disegnare la striscia."""
    return {"ferma": ferma(runs), "da": da_quando(runs)}


def da_richiesta(runs: Path, corpo: object, intestazione: str | None) -> tuple[int, dict]:
    """Il comando che arriva dall'ufficio: (codice, risposta). Vale solo con l'intestazione dei comandi dell'ufficio."""
    dati = corpo if isinstance(corpo, dict) else {}
    azione = dati.get("azione")
    if intestazione != "1" or azione not in ("ferma", "riaccendi"):
        return 400, {"ok": False, "testo": "Richiesta non valida."}
    esito = spegni(runs) if azione == "ferma" else riaccendi(dati.get("conferma"), runs)
    return (200 if esito["ok"] else 409), esito


def main(argomenti: list[str], runs: Path = RUNS) -> int:
    if argomenti == ["stato"]:
        print(motivo(runs) or "casa accesa")
        return int(ferma(runs))
    if argomenti == ["ferma"]:
        esito = spegni(runs)
    elif argomenti[:1] == ["riaccendi"]:
        if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
            print("La casa la riaccende solo Titolare: una sessione di Claude non può.", file=sys.stderr)
            return 2
        esito = riaccendi(argomenti[2] if argomenti[1:2] == ["--conferma"] and len(argomenti) == 3 else None, runs)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(esito["testo"])
    return 0 if esito["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
