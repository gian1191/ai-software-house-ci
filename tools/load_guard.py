"""Limite di carico: la casa non lancia più lavori pesanti di quanti il Mac ne regga.

Un semaforo su file (flock): ogni "classe" di lavoro ha N posti; chi arriva e li trova pieni resta in
coda e lo dice in italiano. Il lock lo tiene il sistema operativo, quindi un processo morto o ucciso
libera il suo posto da solo: niente lock orfani da ripulire. Prima di partire controlla anche il carico
(load average) e la memoria libera, e abbassa la priorità del processo.

    with load_guard.slot("ricerca", say=print):      # 1 ricerca alla volta
        ...
    with load_guard.slot("sviluppo", say=print):     # al massimo 2 sessioni di sviluppo
        ...
    argv = load_guard.niced_argv(["ffmpeg", ...])    # sottoprocesso pesante a bassa priorità

Da riga di comando, per lanciare una cosa pesante in coda:
    python -m tools.load_guard run suite -- .venv/bin/python -m unittest discover -s tests
Con `primo-piano` prima di «--» il Mac non tiene il lavoro in secondo piano: resta `nice`, e restano la coda, i controlli
e il limite di tempo. Vale solo per il tipo «suite» e lo usano solo le prove della pubblicazione (C114).

I posti sono uno solo per tutto il computer, anche fra copie diverse del progetto: stanno nella cartella
~/.ai-software-house/coda (S19c). Se lì non si scrive, ogni copia torna a usare la sua runs/.load-guard e lo dice.
L'attesa si dice nel canale degli errori: l'uscita resta quella del lavoro messo in coda.

Variabili: LOAD_GUARD_OFF=1 spegne tutto (usata dai test), LOAD_GUARD_DIR cambia la cartella dei lock,
LOAD_GUARD_MAX_LOAD (default: 1,5 x numero di core) e LOAD_GUARD_MIN_FREE (% di memoria libera, default 10).
"""
from __future__ import annotations

import fcntl
import functools
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Callable, Iterator, Optional

if not __package__:  # lanciato per percorso: la cima della casa serve a «from tools import …»
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import limite_tempo, sistema, spazio_disco

# Posti per classe. "pesante" copre whisper/ffmpeg anche quando due sessioni diverse li chiedono insieme.
LIMITS = {"ricerca": 1, "sviluppo": 2, "pesante": 1, "suite": 1}
NICE = {"ricerca": 10, "sviluppo": 5, "pesante": 15, "suite": 10}
CHECK_EVERY = 5      # secondi tra un controllo e l'altro mentre si aspetta
SAY_EVERY = 60       # un messaggio al minuto, non uno ogni controllo
MAX_WAIT = 3 * 3600  # dopo tanta attesa non si parte comunque: arriva un avviso (e un altro ogni altrettanto)
MEMINFO = "/proc/meminfo"  # dove Linux dice quanta memoria resta
TASKPOLICY = "/usr/sbin/taskpolicy"  # sul Mac mette un lavoro in secondo piano
ARGOMENTO = r"^[\w ./:=@,+%-]{1,4000}$"  # l'unico tipo di argomento che la coda accetta
PRIMO_PIANO = "primo-piano"  # le prove di main: sui processori lenti del Mac duravano il triplo (C114, misurato il 31/12)
DISCO_PIENO = "poco spazio su disco"  # inizio del motivo quando il guaio è il disco: aspettare non serve


def _comune() -> Path:
    """La cartella dei posti di tutto il computer (Mac e Linux). Con una HOME finta, come nel recinto, è un'altra."""
    return Path.home() / ".ai-software-house" / "coda"


def _della_copia() -> Path:
    return Path(__file__).resolve().parent.parent / "runs" / ".load-guard"


def _si_scrive(base: Path) -> bool:
    """Vero se nella cartella si riesce davvero a creare un file (un recinto può vietarlo)."""
    try:
        base.mkdir(parents=True, exist_ok=True)
        with open(base / "segno", "a", encoding="utf-8"):
            return True
    except OSError:
        return False


def _dir() -> Path:
    scelta = os.environ.get("LOAD_GUARD_DIR")
    if not scelta and _si_scrive(_comune()):
        return _comune()
    base = Path(scelta) if scelta else _della_copia()
    base.mkdir(parents=True, exist_ok=True)
    return base


def _off() -> bool:
    return os.environ.get("LOAD_GUARD_OFF") == "1"


def _memoria_libera_linux(meminfo: str) -> Optional[int]:
    """MemAvailable su MemTotal, in percentuale intera; None se il file o una delle due righe manca."""
    try:
        with open(meminfo, encoding="utf-8") as f:
            righe = dict(riga.split(":", 1) for riga in f if ":" in riga)
        return int(righe["MemAvailable"].split()[0]) * 100 // int(righe["MemTotal"].split()[0])
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError):
        return None


def free_memory_percent(meminfo: str = MEMINFO, piattaforma: Optional[str] = None) -> Optional[int]:
    """Percentuale di memoria libera: su Linux da /proc/meminfo, sul Mac da sysctl (la stessa di memory_pressure); None se non si legge."""
    if sistema.nome(piattaforma or sys.platform) == "linux":
        return _memoria_libera_linux(meminfo)
    try:
        out = subprocess.run(["sysctl", "-n", "kern.memorystatus_level"], capture_output=True, text=True, timeout=5).stdout
        return int(out.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def busy_reason() -> Optional[str]:
    """Perché il Mac è troppo occupato per un lavoro nuovo, o None se si può partire."""
    max_load = float(os.environ.get("LOAD_GUARD_MAX_LOAD") or 1.5 * (os.cpu_count() or 4))
    min_free = int(os.environ.get("LOAD_GUARD_MIN_FREE") or 10)
    try:
        load = os.getloadavg()[0]
    except OSError:
        load = 0.0
    if load > max_load:
        return f"carico alto ({load:.1f} su {max_load:.0f})"
    free = free_memory_percent()
    if free is not None and free < min_free:
        return f"poca memoria libera ({free}%)"
    return disco_pieno()


def disco_pieno() -> Optional[str]:
    """Perché il disco è troppo pieno per un lavoro pesante (livello «critico» di spazio_disco), o None."""
    try:
        libero, totale = spazio_disco.leggi_spazio(str(_dir()))
    except OSError:
        return None
    if spazio_disco.livello_spazio(libero, totale) == "critico":
        return f"{DISCO_PIENO} ({libero:.1f} GB liberi)"
    return None


def coda_accetta(parole: list[str]) -> bool:
    """Vero se la coda non rifiuta nessun argomento di `parole`."""
    return all(re.match(ARGOMENTO, parola) for parola in parole[1:])


def prefisso_coda(kind: str, radice: str) -> str:
    """Quello che si scrive davanti a un comando per metterlo in coda, da qualunque cartella.

    Lancia il foglio per percorso: non tocca PYTHONPATH, che resta quello del comando, e vale anche dopo `nice`."""
    return f"python3 {shlex.quote(os.path.join(radice, 'tools', 'load_guard.py'))} run {kind} -- "


def lower_priority(kind: str) -> None:
    """Abbassa la priorità del processo corrente (e dei suoi figli, che la ereditano)."""
    try:
        os.nice(NICE.get(kind, 10))
    except OSError:
        pass


def secondi_massimi(kind: str) -> int:
    """Tempo massimo di un comando: LOAD_GUARD_LIMITE_SECONDI se è un intero positivo, altrimenti 90 minuti per le suite e 30 per il resto."""
    valore = os.environ.get("LOAD_GUARD_LIMITE_SECONDI", "")
    if valore.isdigit() and int(valore) > 0:
        return int(valore)
    return 5400 if kind == "suite" else 1800


@functools.lru_cache(maxsize=None)
def _secondo_piano_permesso(programma: str) -> bool:
    """Vero se `programma` (taskpolicy) può mettere un lavoro in secondo piano; se no lo dice, una volta sola.

    Lo si chiede con un comando che non fa niente: dentro la stanza chiusa di Claude il Mac rifiuta e il comando non
    parte. Provare con il lavoro vero e guardarne l'errore vorrebbe dire rischiare di lanciarlo due volte (S19d)."""
    try:
        permesso = subprocess.run([programma, "-b", "/usr/bin/true"], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        permesso = False
    if not permesso:
        print("⚠️ qui il Mac non permette di mettere il lavoro in secondo piano: parte lo stesso", file=sys.stderr, flush=True)
    return permesso


def niced_argv(argv: list[str], kind: str = "pesante", primo_piano: bool = False) -> list[str]:
    """Il comando con priorità bassa: su macOS anche taskpolicy -b (CPU e disco in secondo piano), se è permesso.

    Con `primo_piano` resta solo `nice`."""
    if _off():
        return list(argv)
    prefix = ["nice", "-n", str(NICE.get(kind, 10))]
    if not primo_piano and sys.platform == "darwin" and Path(TASKPOLICY).exists() and _secondo_piano_permesso(TASKPOLICY):
        prefix = [TASKPOLICY, "-b", *prefix]
    return [*prefix, *argv]


class Slot:
    """Un posto tenuto: finché vive il processo (o fino a release) gli altri non lo prendono."""

    def __init__(self, kind: str, fd: Optional[int], index: int = 0):
        self.kind, self._fd, self.index = kind, fd, index
        self._preso = time.monotonic()

    def release(self) -> None:
        if self._fd is not None:
            with suppress(Exception):  # serve solo alle stime: un lavoro riuscito non diventa rosso per questo
                from tools import stima_coda
                stima_coda.registra(self.kind, time.monotonic() - self._preso)
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
                os.close(self._fd)
            finally:
                self._fd = None


def _try_take(kind: str) -> Optional[Slot]:
    for i in range(LIMITS[kind]):
        fd = os.open(_dir() / f"{kind}.{i}.lock", os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            continue
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        return Slot(kind, fd, i)
    return None


def _stima_minuti(kind: str) -> Optional[int]:
    """Tra quanti minuti si libera un posto, o None: senza la stima (Python 3.9 non la carica) si aspetta lo stesso."""
    try:
        from tools import stima_coda
        return stima_coda.stima_minuti(kind)
    except Exception:  # noqa: BLE001
        return None


def _avvisa_coda(kind: str, what: str, ore: float, notifica: Optional[Callable[[str], None]] = None) -> None:
    """Avviso sul Mac e riga in runs/avvisi: «in coda da N ore». Non solleva mai: l'attesa continua."""
    testo = f"in coda da {ore:.0f} ore: {kind}"
    try:
        if notifica is None:
            from tools import rimetti_non_pronti
            notifica = rimetti_non_pronti.notifica_mac
        notifica(testo)
    except Exception:  # noqa: BLE001
        pass
    try:
        base = Path(os.environ.get("LOAD_GUARD_AVVISI") or Path(__file__).resolve().parent.parent / "runs" / "avvisi")
        base.mkdir(parents=True, exist_ok=True)
        with open(base / f"coda-{kind}.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M')} {testo} («{what}»)\n")
    except OSError:
        pass


def acquire(kind: str, say: Optional[Callable[[str], None]] = None, label: str = "",
            max_wait: float = MAX_WAIT, lower: bool = True,
            notifica: Optional[Callable[[str], None]] = None) -> Slot:
    """Aspetta un posto della classe e che il Mac sia abbastanza libero, poi lo prende.

    Non parte mai «tanto per»: ogni `max_wait` secondi di attesa manda un avviso e continua ad aspettare."""
    if kind not in LIMITS:
        raise ValueError(f"classe di lavoro sconosciuta: {kind}")
    if _off():
        return Slot(kind, None)
    say = say or (lambda text: None)
    what = label or kind
    start, last_say, slot = time.monotonic(), 0.0, None
    next_avviso = max_wait
    if not os.environ.get("LOAD_GUARD_DIR") and _dir() != _comune():
        say("⚠️ la coda comune del computer non si scrive: conto solo i lavori di questa copia")
    while True:
        waited = time.monotonic() - start
        if slot is None:
            slot = _try_take(kind)
        why = None if slot is None else busy_reason()
        if slot is not None and why is None:
            break
        if waited >= next_avviso:
            next_avviso += max_wait
            say(f"⚠️ «{what}» è in coda da {waited / 3600:.0f} ore: continuo ad aspettare")
            _avvisa_coda(kind, what, waited / 3600, notifica)
        if time.monotonic() - last_say >= SAY_EVERY or last_say <= 0.0:
            last_say = time.monotonic()
            if slot is None:
                minuti = _stima_minuti(kind)
                extra = f", parte tra circa {minuti} min" if minuti else ""
                say(f"⏳ In attesa: il Mac è occupato con altri lavori {kind} ({LIMITS[kind]} alla volta). «{what}» è in coda{extra}")
            else:
                say(f"⏳ In attesa: il Mac è occupato, {why}. «{what}» parte appena si libera")
        time.sleep(CHECK_EVERY)
    if lower:
        lower_priority(kind)
    return slot


@contextmanager
def slot(kind: str, say: Optional[Callable[[str], None]] = None, label: str = "", **kw) -> Iterator[Slot]:
    held = acquire(kind, say, label, **kw)
    try:
        yield held
    finally:
        held.release()


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "run" and "--" in argv:
        kind, cmd = argv[1], argv[argv.index("--") + 1:]
        primo_piano = kind == "suite" and argv[2] == PRIMO_PIANO
        if kind not in LIMITS or not cmd or cmd[0].startswith("-") or shutil.which(cmd[0]) is None:
            print("Uso: load_guard run <tipo> -- <comando>: tipo o comando non validi", flush=True)
            return 2
        with slot(kind, say=lambda t: print(t, file=sys.stderr, flush=True), label=" ".join(cmd)[:60], lower=False):
            # Il figlio non rifà la coda: il suo posto lo tengo io (altrimenti una suite che lancia run_tests si bloccherebbe).
            command = [str(shutil.which(cmd[0]))]
            for arg in cmd[1:]:
                if not re.match(ARGOMENTO, arg):
                    print("Uso: load_guard run <tipo> -- <comando>: argomento non valido", flush=True)
                    return 2
                command.append(arg)
            return limite_tempo.esegui_con_limite(niced_argv(command, kind, primo_piano), secondi_massimi(kind),
                                                  env={**os.environ, "LOAD_GUARD_OFF": "1"})
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
