"""Il recinto: il codice scritto dai modelli gira chiuso, prima che qualcuno lo abbia letto.

Il recinto parte da «tutto vietato» e apre solo le poche porte che servono per lavorare (K41):
quello a cui nessuno ha pensato resta chiuso da solo. Dentro il recinto il codice:
- non può usare la rete (niente internet, niente servizi accesi sul computer);
- non può leggere la cartella personale dell'utente (documenti, cronologia, chiavi: tutta chiusa,
  K42), i file `.env` e le parti private della casa (sessioni, impostazioni, banche dati: tutto
  quello che non è già nel progetto su GitHub). Della cartella personale si riaprono, in sola
  lettura, solo il codice della casa e le cartelle degli strumenti che stanno nel PATH;
- può scrivere solo nella cartella del lavoro e in una cartella provvisoria solo sua (K43);
- non vede le cartelle provvisorie in comune con il resto del computer ($TMPDIR, /tmp): lì
  programmi che girano fuori (npm, node) raccolgono memorie e le eseguono senza chiedersi chi le ha scritte;
- non parla con i servizi del Mac (schermo, Spotlight, impostazioni, portachiavi, appunti), non vede
  gli altri dischi né i programmi che girano fuori, e non può fermarli.

`chiuso(cmd, worktree)` è il modo di usarlo: un gestore di contesto che crea la cartella provvisoria
del comando, dà il comando avvolto nel recinto, pronto per `subprocess.run`, e alla fine butta la
cartella. La regola «una provvisoria nuova per comando» non dipende dal Mac: il recinto di Linux
(ordine O05) la riusa così com'è. Sul Mac il recinto è il programma PROGRAMMA_MAC (già nel sistema, gratuito),
su Linux è PROGRAMMA_LINUX (`bwrap`, bubblewrap: libero e gratuito). Dove il recinto non c'è, o il sistema
non lo lascia partire, `comando` alza `RecintoMancante`: la casa si ferma, non prosegue senza.
Il profilo del Mac sta in `_profilo_mac`, la stanza di Linux in `_stanza_linux`: le regole sono le stesse,
e chi usa `comando` non vede la differenza.
"""
from __future__ import annotations

import argparse
import fcntl
import itertools
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from tools import ambiente_pulito, cache_controlli, sistema

PROGRAMMA_MAC = "/usr/bin/sandbox-exec"  # solo-mac: ok (scelto con sistema.nome; Linux = ordine O05)
# bubblewrap: sempre da qui, mai dal PATH (lì potrebbe essercene uno finto).
PROGRAMMA_LINUX = "/usr/bin/bwrap"

# Cartelle dell'utente con le chiavi: mai leggibili dal codice dei modelli, e mai riaperte
# nemmeno se una loro sottocartella sta nel PATH.
CARTELLE_CHIAVI = (".ssh", ".config", ".aws", ".gnupg")
# Altri posti della cartella personale con chiavi (B95): la chiave di Telegram e le parole private
# della casa, i dati della casa sul Mac, i file sciolti con le password di git, npm e pip.
# La cartella personale è già tutta chiusa (K42): questi divieti per nome sono la seconda difesa.
ALTRE_CHIAVI = (".house-notify", "Library/Application Support/AiSoftwareHouse",
                ".netrc", ".npmrc", ".pypirc", ".git-credentials")
# I file con le chiavi, ovunque (K83): i nomi che cominciano con `.env` (`.env`, `.env.locale`,
# `.env.example`) e quelli che finiscono proprio in `.env` (`telegram.env`). Un file di codice con
# `.env.` in mezzo al nome (`jest.env.js`, `config.env.ts`) invece si legge.
NOMI_CON_CHIAVI = '(regex #"/\\.env(\\.[^/]*)?$") (regex #"\\.env$")'
# Cartelle della cartella personale che il PATH non riapre mai (K42): le chiavi, e ~/Library
# (portachiavi, dati dei browser e delle app).
MAI_RIAPERTE = ("Library", *CARTELLE_CHIAVI, ".house-notify")
# Come si chiama, dentro uno strumento installato, la cartella dei programmi che finisce nel PATH.
CARTELLE_DEI_PROGRAMMI = ("bin", "sbin")

# Parti private della casa (quelle che .gitignore tiene fuori da GitHub): sessioni, impostazioni,
# banche dati, materiale locale. Il codice della casa invece resta leggibile: è già su GitHub e
# serve per far girare i controlli (land_checks) e il Python della casa (.venv).
CASA_PRIVATA = ("runs", "work", "databases", "analisi", "skills-sorgenti", "regole", ".claude",
                "house-config.json")
# K44: i file delle chiavi e dei certificati privati nelle cartelle della casa (tenuti fuori da GitHub come
# i .env): mai leggibili, anche scritti con le maiuscole. Quelli delle librerie del Python della casa (.venv:
# i certificati pubblici delle autorità, per esempio di certifi) restano leggibili.
ESTENSIONI_DELLE_CHIAVI = ("pem", "key", "p12")
# Nel lavoro si riaprono solo i .pem delle librerie Python (sotto una cartella site-packages): sono i certificati
# pubblici, per esempio quello di certifi che pip e httpx leggono, quando il progetto ha il suo .venv nel lavoro.
# I .key e i .p12 restano chiusi anche lì, e i .pem fuori dalle librerie pure.
LIBRERIE_PYTHON = "site-packages"
CERTIFICATI_DELLE_LIBRERIE = ("pem",)
# K48: se git non sa dire di quale progetto è copia la casa che gira, si nasconde anche questa
# cartella della cartella personale, se c'è (l'unico percorso scritto a mano).
CASA_DI_RIPIEGO = "Ai-Software-House"

# Cartelle provvisorie in comune con il resto del computer (la $TMPDIR dell'utente sta sotto
# /private/var/folders): dal recinto non si leggono e non si scrivono (K43).
# I nomi sono composti da pezzi: qui nessuno ci scrive, l'elenco serve solo a vietarle, e un nome
# di cartella aperta a tutti scritto per intero sembra a Sonar (S5443) un posto dove si creano file.
_PRIVATA_DEL_MAC = Path("/private")
PROVVISORIE_COMUNI = tuple(str(_PRIVATA_DEL_MAC / pezzo) for pezzo in ("var/folders", "tmp", "var/tmp"))


# Programmi e servizi del Mac che fanno da «citofono»: chiedono a qualcuno fuori dal recinto di
# agire al posto del codice (aprire il Terminale, leggere il portachiavi o gli appunti, lanciare lavori).
SERVIZI_CITOFONO = (
    "com.apple.coreservices.launchservicesd",  # open: avvia app e script fuori dal recinto
    "com.apple.coreservices.appleevents",      # Apple Events (script verso altre app)
    "com.apple.SecurityServer",                # portachiavi
    "com.apple.securityd",
    "com.apple.securityd.xpc",
    "com.apple.pasteboard.1",                  # appunti
)
PROGRAMMI_CITOFONO = ("/usr/bin/open", "/usr/bin/" + "osascript", "/bin/launchctl", "/usr/bin/security",  # solo-mac: ok (divieti nel profilo del Mac)
                      "/usr/bin/pbpaste", "/usr/bin/pbcopy")


# --- K41: il recinto parte da «tutto vietato» ---------------------------------------------------
# Quello che non è scritto qui sotto resta chiuso da solo: gli altri servizi del Mac (schermo,
# Spotlight, impostazioni, dischi), gli altri dischi, i programmi che girano fuori. Ogni porta è
# stata trovata provando sul Mac che senza di lei Python, node, git o pytest non partono.

# Le poche operazioni di sistema senza cui nessun programma parte.
OPERAZIONI_DI_BASE = (
    # far nascere altri programmi: sh che lancia python, pytest che lancia le prove
    "(allow process-fork)",
    # eseguire un programma: parte solo quello che si può leggere (provato: un file chiuso in lettura non parte)
    "(allow process-exec)",
    # caricare le librerie e i moduli compilati di Python e node: anche qui solo da file che si possono leggere
    "(allow file-map-executable)",
    # fermare i propri figli (un tempo massimo scaduto); mai un programma che gira fuori dal recinto
    "(allow signal (target same-sandbox))",
    # leggere com'è fatto il computer (processori, memoria, versione del sistema): senza, ogni programma si ferma subito
    "(allow sysctl-read)",
    # i semafori di Python (multiprocessing, prove in parallelo): solo con i nomi che usa lui, «/mp-…» (G41)
    '(allow ipc-posix-sem (ipc-posix-name-prefix "/mp-"))',
    # la radice del disco: ogni programma la guarda mentre parte
    '(allow file-read* (literal "/"))',
)
# Cose che sul Mac «tutto vietato» da solo non chiude (provato: con il solo `deny default` da dentro
# si vedevano ancora l'elenco dei programmi accesi fuori e il numero di serie del computer).
DIVIETI_OLTRE_IL_DEFAULT = (
    # sapere quali programmi girano sul Mac e da dove: solo i propri figli
    "(deny process-info*)",
    "(allow process-info* (target same-sandbox))",
    # le schede del computer (numero di serie, dischi, periferiche)
    "(deny iokit-get-properties)",
    # la memoria permanente del Mac
    "(deny nvram*)",
)
# Le cartelle di sistema che si leggono (mai scrivono): il sistema e i programmi di base.
CARTELLE_DI_SISTEMA = (
    "/System",                              # il sistema operativo e le sue librerie
    "/usr", "/bin", "/sbin",                # i programmi di base (sh, env, git, cc) e quelli messi in /usr/local
    "/private/etc",                         # le impostazioni di sistema che tutti leggono (shell, certificati)
    "/private/var/select",                  # quale `sh` usare
    "/private/var/db/timezone",             # i fusi orari: senza, le date escono in un'altra ora
    "/Library/Developer/CommandLineTools",  # git, make e il compilatore veri: /usr/bin/git è solo un rinvio a qui
    "/private/var/db/xcode_select_link",    # il rinvio che dice a /usr/bin/git dove sono gli attrezzi: senza, git non parte
)
# Passaggi: si vede che ci sono (i programmi risalgono i percorsi e seguono i rinvii /etc, /var, /tmp),
# non cosa contengono.
# (I nomi sono composti da pezzi per lo stesso motivo di PROVVISORIE_COMUNI: qui nessuno ci scrive.)
PASSAGGI_DI_SISTEMA = tuple(os.sep + pezzo for pezzo in (
    "etc", "var", "tmp", "private", "private/var", "private/var/db", "Library", "Library/Developer",
    "dev", "dev/stdin", "dev/stdout", "dev/stderr"))
# Accanto ai programmi di Homebrew stanno i dati dei suoi servizi (banche dati locali, registri): mai.
DATI_DEI_SERVIZI = ("/usr/local/var", "/opt/homebrew/var")  # solo-mac: ok (divieti nel profilo del Mac)
# Le impostazioni di Homebrew (G41): quando la sua cartella è riaperta (i suoi programmi stanno nel PATH)
# di questa cartella si leggono solo i certificati pubblici e le impostazioni di openssl (openssl@3,
# openssl@4…): provato nel recinto, Python e node con le loro librerie di openssl leggono solo quelli.
# Più `gitconfig`, il file che il git di Homebrew legge per forza quando c'è (senza, si ferma).
# Il resto (completamenti, caratteri, impostazioni e certificati privati di altri servizi) resta chiuso.
IMPOSTAZIONI_HOMEBREW = Path("/opt/homebrew/etc")  # solo-mac: ok (divieti nel profilo del Mac)
IMPOSTAZIONI_HOMEBREW_APERTE = ("ca-certificates", "gitconfig")
IMPOSTAZIONI_HOMEBREW_APERTE_PER_PREFISSO = ("openssl",)
# Quando un «bin» sta in fondo nella cartella personale si riapre la cartella che lo contiene, con le
# sue librerie (G41): lì dentro si richiudono subito i nomi delle chiavi, come nel resto del recinto.
NOMI_CHIUSI_ACCANTO_AI_PROGRAMMI = (r"\.env[^/]*", r"\.npmrc", r"\.netrc", r"credentials[^/]*",
                                    r"[^/]*\.pem", r"[^/]*\.key")
CARTELLE_CHIUSE_ACCANTO_AI_PROGRAMMI = (r"\.ssh", r"\.aws", r"\.config/gh")
# I soli file di /dev che servono: buttare l'uscita (/dev/null), numeri a caso, e i canali già aperti
# del comando (/dev/fd: la sua entrata e la sua uscita). Non il terminale (/dev/tty) né i dischi.
# K44: in /dev si scrive solo qui (niente file nuovi): già più stretto di /dev/null, /dev/tty e /dev/dtracehelper.
DISPOSITIVI_LETTI_E_SCRITTI = ("/dev/null",)
DISPOSITIVI_SOLO_LETTI = ("/dev/zero", "/dev/random", "/dev/urandom")
CANALI_APERTI = "/dev/fd"
# Nessun servizio del Mac (mach-lookup) è aperto: Python, node, git e pytest partono senza. Se un giorno
# ne servisse uno va aggiunto qui per nome, con il motivo, e provato in tests/test_recinto.py.
SERVIZI_APERTI: tuple[str, ...] = ()


class RecintoMancante(RuntimeError):
    """Il recinto non c'è su questo computer: il codice dei modelli non si fa girare."""


class LavoroNonAmmesso(RecintoMancante):
    """La cartella del lavoro aprirebbe il recinto (la casa, la cartella personale, la radice...)."""


class ProgrammaRimastoAcceso(RecintoMancante):
    """Finito il comando, un programma lasciato acceso dal lavoro non si spegne (G37): il passo fallisce.

    È un RecintoMancante perché chi usa il recinto lo tratta già così: il passo non è riuscito."""


def casa_della_casa() -> Path:
    """La cartella della casa (la stessa di orchestrator.HOUSE_DIR)."""
    return Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent.parent)).resolve()


def _partenza() -> Path:
    """La cartella da cui gira questo codice: la casa vera o una sua copia (work/<tema>)."""
    return Path(__file__).resolve().parent.parent


def _principale(partenza: Path, esegui=subprocess.run) -> Path | None:
    """La cartella principale del progetto git a cui appartiene `partenza` (per una copia in work/<tema>, la
    casa vera), letta con `git rev-parse --git-common-dir`. None se git non risponde."""
    senza_git = {nome: valore for nome, valore in os.environ.items() if not nome.startswith("GIT_")}
    try:
        esito = esegui(["git", "-C", str(partenza), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True, timeout=30, check=False, env=senza_git)
    except (OSError, subprocess.SubprocessError):
        return None
    comune = Path(esito.stdout.strip())
    if esito.returncode != 0 or not comune.is_absolute() or comune.name != ".git":
        return None
    return _vero(comune.parent)


def case_della_casa(partenza: Path | None = None, case_utente: list[Path] | None = None,
                    esegui=subprocess.run) -> list[Path]:
    """K48: tutte le cartelle della casa che il recinto conosce, per nasconderne le parti private.

    Quella di ASH_HOME se c'è, quella da cui è partito il codice (`partenza`) e la cartella principale del
    progetto git di cui è copia; se git non risponde, ~/Ai-Software-House se c'è. Così, se la casa gira da
    una sua copia, restano nascoste anche le sessioni, le impostazioni e le banche dati della casa vera."""
    partenza = _vero(partenza) if partenza is not None else _partenza()
    case = [_vero(os.environ["ASH_HOME"])] if os.environ.get("ASH_HOME") else []
    case.append(partenza)
    principale = _principale(partenza, esegui)
    if principale is not None:
        case.append(principale)
    else:
        ripieghi = (c / CASA_DI_RIPIEGO for c in (case_utente if case_utente is not None else _case_utente()))
        case += [_vero(r) for r in ripieghi if r.is_dir()]
    return list(dict.fromkeys(case))


def _ha_sandbox_exec() -> bool:
    return os.path.exists(PROGRAMMA_MAC)


def cartella_provvisorie() -> Path:
    """Dove nascono le cartelle provvisorie dei comandi: runs/.provvisorie della casa.

    Nessun lavoro può essere qui dentro né contenerla (vedi _controlla_lavoro: niente cartelle
    con il punto sotto runs/), quindi il recinto di un altro lavoro non la apre mai in scrittura;
    e la casa non la usa per nient'altro."""
    return casa_della_casa() / "runs" / ".provvisorie"


@dataclass(frozen=True)
class Chiuso:
    """Un comando pronto a girare nel recinto: `argv` per subprocess.run, la sua cartella
    provvisoria e, lì dentro, una casa finta vuota da passare come HOME."""
    argv: list[str]
    provvisoria: Path
    casa_finta: Path


@contextmanager
def chiuso(cmd: str | list[str], worktree: Path | str, piattaforma: str = sys.platform, *,
           scorta: Path | str | None = None, percorso: str | None = None) -> Iterator[Chiuso]:
    """Il comando nel recinto con una cartella provvisoria nuova, solo sua, buttata all'uscita.

    Il comando la riceve come TMPDIR, TMP e TEMP; la casa finta (HOME) sta lì dentro. Se il
    recinto manca alza RecintoMancante e non resta niente sul disco. `percorso` è il PATH che
    avrà il comando, se è diverso da quello di chi chiama (vedi `comando`)."""
    base = cartella_provvisorie()
    base.mkdir(parents=True, exist_ok=True)
    provvisoria = _vero(tempfile.mkdtemp(prefix="recinto-", dir=base))
    # Il numero del gruppo dei programmi del comando: accanto alla provvisoria, dove il recinto non scrive.
    segno_gruppo = provvisoria.with_name(provvisoria.name + ".gruppo")
    consegnato = False
    with _solo_nel_lavoro(worktree, piattaforma):  # O05, solo su Linux: se ne va per ultimo, a programmi spenti
        # L'ora si prende adesso, finita l'attesa: chi è nato mentre si aspettava non è di questo comando, e non si spegne.
        inizio = time.time()
        try:
            casa_finta = provvisoria / "casa"
            casa_finta.mkdir()
            argv = comando(cmd, worktree, piattaforma=piattaforma, provvisoria=provvisoria, scorta=scorta,
                           percorso=percorso)
            consegnato = True
            yield Chiuso([*_lanciatore(segno_gruppo), *argv], provvisoria, casa_finta)
        finally:
            try:
                if consegnato:  # G37: finito il comando, niente di quello che ha acceso resta acceso
                    spegni_rimasti((_vero(worktree), provvisoria), _gruppi(segno_gruppo), inizio)
            finally:
                segno_gruppo.unlink(missing_ok=True)
                shutil.rmtree(provvisoria, ignore_errors=True)


# --- G37: finito il comando, il recinto spegne tutto quello che il comando ha acceso ---------------
# Il comando parte in un gruppo di programmi tutto suo: il lanciatore (fuori dal recinto) apre una
# sessione nuova, scrive il numero del gruppo nel segno e diventa il recinto. All'uscita si spengono
# il gruppo intero e chi ne è scappato con `setsid`: i programmi rimasti orfani, nati dopo l'inizio
# del comando, che nominano la cartella del lavoro o la provvisoria (dove sta la casa finta) tra gli
# argomenti o ci lavorano dentro. Mai chi chiama, i suoi antenati, i suoi figli ancora vivi, né i
# programmi di un altro utente. Prima con garbo (SIGTERM), dopo un secondo per forza (SIGKILL).
SECONDI_PER_SPEGNERE = 5.0
SECONDI_DI_GARBO = 1.0
# I secondi di `ps` sono interi: un programma nato insieme al comando può sembrare nato un attimo prima.
MARGINE_DI_PARTENZA = 1.0
_LANCIATORE = (
    "import os, sys\n"
    "try:\n    os.setsid()\n"
    "except OSError:\n    pass\n"  # già capo di un gruppo suo (start_new_session di chi chiama): va bene così
    "with open(sys.argv[1], 'a') as segno:\n    segno.write(str(os.getpgrp()) + '\\n')\n"
    "os.execvp(sys.argv[2], sys.argv[2:])\n")  # come subprocess: un nome senza cartella si cerca nel PATH


def _lanciatore(segno: Path) -> list[str]:
    """Il pezzo che apre il gruppo del comando e lo annota nel segno, prima di entrare nel recinto."""
    return [sys.executable, "-I", "-S", "-c", _LANCIATORE, str(segno)]


def _gruppi(segno: Path) -> set[int]:
    """I gruppi annotati dal lanciatore (uno per ogni volta che il comando è partito)."""
    try:
        righe = segno.read_text().split()
    except OSError:
        return set()
    return {int(riga) for riga in righe if riga.isdigit() and int(riga) > 1}


@dataclass(frozen=True)
class Processo:
    """Un programma acceso, come lo vede `ps`."""
    pid: int
    genitore: int
    gruppo: int
    utente: int
    partito: float
    stato: str
    comando: str


def _secondi(durata: str) -> int:
    """Da quanto gira un programma, nel modo di `ps` ([[giorni-]ore:]minuti:secondi), in secondi."""
    giorni, _, resto = durata.rpartition("-")
    secondi = 0
    for numero in resto.split(":"):
        secondi = secondi * 60 + int(numero)
    return secondi + int(giorni or 0) * 86400


def _leggi_ps(testo: str, adesso: float) -> list[Processo]:
    processi = []
    for riga in testo.splitlines():
        parti = riga.split(None, 6)
        if len(parti) < 6 or not all(p.isdigit() for p in parti[:4]):
            continue
        pid, genitore, gruppo, utente = (int(p) for p in parti[:4])
        processi.append(Processo(pid, genitore, gruppo, utente, adesso - _secondi(parti[4]), parti[5],
                                 parti[6] if len(parti) > 6 else ""))
    return processi


def _processi(esegui=subprocess.run) -> list[Processo]:
    """Tutti i programmi accesi sul computer, con `ps` (uguale su Mac e su Linux)."""
    adesso = time.time()
    ps = shutil.which("ps") or "/bin/ps"
    try:
        esito = esegui([ps, "-A", "-o", "pid=,ppid=,pgid=,uid=,etime=,stat=,command="], capture_output=True,
                       text=True, timeout=30, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError) as errore:
        raise ProgrammaRimastoAcceso(f"non riesco a vedere i programmi accesi (ps): {errore}") from errore
    if esito.returncode != 0:
        raise ProgrammaRimastoAcceso(f"non riesco a vedere i programmi accesi (ps): {esito.stderr.strip()}")
    return _leggi_ps(esito.stdout, adesso)


def _cartelle_da_proc(pids, proc: Path) -> dict[int, Path]:
    cartelle = {}
    for pid in pids:
        try:
            cartelle[pid] = Path(os.readlink(proc / str(pid) / "cwd"))
        except OSError:
            continue
    return cartelle


def _cartelle_da_lsof(pids, esegui=subprocess.run) -> dict[int, Path]:
    lsof = shutil.which("lsof", path=os.pathsep.join((os.environ.get("PATH", ""), "/usr/sbin", "/usr/bin")))
    if lsof is None:
        return {}
    try:
        esito = esegui([lsof, "-w", "-n", "-P", "-a", "-d", "cwd", "-p", ",".join(map(str, pids)), "-Fpn"],
                       capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return {}
    cartelle, pid = {}, None
    for riga in esito.stdout.splitlines():
        if riga.startswith("p") and riga[1:].isdigit():
            pid = int(riga[1:])
        elif riga.startswith("n") and pid is not None:
            cartelle[pid] = Path(riga[1:])
    return cartelle


def _cartelle_di_lavoro(pids, proc: Path = Path("/proc")) -> dict[int, Path]:
    """La cartella dove lavora ogni programma: da /proc su Linux, da `lsof` sul Mac."""
    if (proc / "self" / "cwd").exists():
        return _cartelle_da_proc(pids, proc)
    return _cartelle_da_lsof(pids)


def _nomina(comando: str, segni) -> bool:
    """Il comando nomina una delle cartelle (lei o qualcosa dentro, non una cartella dal nome più lungo)."""
    return any(re.search(re.escape(str(segno)) + r"(?![^/\s'\"])", comando) for segno in segni)


def _dentro(cartella: Path, segni) -> bool:
    return any(cartella == segno or segno in cartella.parents for segno in segni)


def _da_spegnere(processi: list[Processo], io: int, gruppi: set[int], segni, inizio: float,
                 cartelle=_cartelle_di_lavoro) -> list[Processo]:
    """I programmi lasciati accesi dal comando: quelli del suo gruppo e quelli scappati con `setsid`."""
    tutti = {p.pid: p for p in processi}
    antenati, pid = set(), io
    while pid in tutti and pid not in antenati:
        antenati.add(pid)
        pid = tutti[pid].genitore
    antenati.add(io)
    recenti = {p.pid: p for p in processi
               if p.utente == os.getuid() and p.pid not in antenati and not p.stato.startswith("Z")
               and p.partito >= inizio - MARGINE_DI_PARTENZA}

    def radice(pid):
        """Il primo antenato nato prima del comando: 1 per un orfano, chi chiama per un suo figlio."""
        visti = set()
        while pid in recenti and pid not in visti:
            visti.add(pid)
            pid = recenti[pid].genitore
        return pid

    mio_gruppo = os.getpgrp()
    presi = {pid for pid, p in recenti.items() if p.gruppo in gruppi and p.gruppo != mio_gruppo}
    orfani = [pid for pid in recenti if pid not in presi and radice(pid) in (0, 1)]
    presi |= {pid for pid in orfani if _nomina(recenti[pid].comando, segni)}
    da_guardare = [pid for pid in orfani if pid not in presi]
    if da_guardare:
        dove = cartelle(da_guardare)
        presi |= {pid for pid in da_guardare if pid in dove and _dentro(dove[pid], segni)}
    nuovi = presi
    while nuovi:  # e i loro figli, anche se non nominano niente
        nuovi = {pid for pid, p in recenti.items() if pid not in presi and p.genitore in presi}
        presi |= nuovi
    return [recenti[pid] for pid in sorted(presi)]


def _manda(segnale: int, rimasti: list[Processo], gruppi: set[int]) -> None:
    for gruppo in {p.gruppo for p in rimasti} & gruppi:
        try:
            os.killpg(gruppo, segnale)
        except OSError:
            pass
    for processo in rimasti:
        try:
            os.kill(processo.pid, segnale)
        except OSError:
            pass


def spegni_rimasti(segni, gruppi: set[int], inizio: float, *, attesa: float = SECONDI_PER_SPEGNERE,
                   elenca=_processi, cartelle=_cartelle_di_lavoro) -> None:
    """Spegne i programmi lasciati accesi da un comando (G37) e aspetta che non ce ne sia più nessuno.

    `segni` sono le cartelle del comando (il lavoro e la provvisoria), `gruppi` i gruppi annotati dal
    lanciatore, `inizio` l'ora in cui il comando è partito. Se dopo `attesa` secondi qualcosa è ancora
    vivo alza ProgrammaRimastoAcceso, con il numero e il comando di ognuno."""
    partenza = time.monotonic()
    while True:
        rimasti = _da_spegnere(elenca(), os.getpid(), gruppi, segni, inizio, cartelle)
        if not rimasti:
            return
        trascorsi = time.monotonic() - partenza
        if trascorsi >= attesa:
            elenco = "; ".join(f"{p.pid} {p.comando}" for p in rimasti)
            raise ProgrammaRimastoAcceso(f"il lavoro ha lasciato acceso un programma che non si spegne: {elenco}")
        _manda(signal.SIGTERM if trascorsi < SECONDI_DI_GARBO else signal.SIGKILL, rimasti, gruppi)
        time.sleep(0.1)


def comando(cmd: str | list[str], worktree: Path | str, piattaforma: str = sys.platform, *,
            provvisoria: Path | str, scorta: Path | str | None = None,
            percorso: str | None = None) -> list[str]:
    """Il comando avvolto nel recinto. Un testo gira con /bin/sh -c, una lista così com'è.

    `provvisoria` è la cartella provvisoria solo di questo comando (la crea e la butta `chiuso`):
    l'unica scrivibile oltre al lavoro, data al comando come TMPDIR, TMP e TEMP, così non
    dipende dall'ambiente di chi chiama (K43).
    Nessun comando ha la rete, nemmeno l'installazione dei pacchetti: i pacchetti li scarica la
    casa da fuori (tools/scarico_pacchetti.py) e `scorta` è la cartella dove li ha messi, che il
    recinto può solo leggere (K40).
    `percorso` è il PATH con cui girerà il comando (se manca: quello di chi chiama): le cartelle
    degli strumenti che stanno lì e si trovano sotto la cartella personale restano leggibili (K42).
    """
    argv = ["/bin/sh", "-c", cmd] if isinstance(cmd, str) else [str(parte) for parte in cmd]
    _controlla_lavoro(Path(worktree))
    if scorta is not None:
        _controlla_lavoro(Path(scorta))  # la scorta non può aprire la casa, la cartella personale o le chiavi
    provvisoria = _vero(provvisoria)
    argv = ["/usr/bin/env", *(f"{nome}={provvisoria}" for nome in ("TMPDIR", "TMP", "TEMP")), *argv]
    computer = sistema.nome(piattaforma)
    if computer == "mac":
        if not _ha_sandbox_exec():
            raise RecintoMancante(f"recinto mancante: {PROGRAMMA_MAC} non c'è, il codice dei modelli non si fa girare")
        profilo = _profilo_mac(Path(worktree), provvisoria, scorta=scorta, percorso=percorso)
        return [PROGRAMMA_MAC, "-p", profilo, *argv]
    if computer == "linux":
        manca = _manca_su_linux()
        if manca is not None:
            raise RecintoMancante(f"recinto mancante: {manca}, il codice dei modelli non si fa girare")
        stanza = _stanza_linux(Path(worktree), provvisoria, scorta=scorta, percorso=percorso)
        if sum(len(mossa) + 1 for mossa in stanza) > MOSSE_LINUX_BYTE or len(stanza) + len(argv) > MOSSE_LINUX_PAROLE:
            raise LavoroNonAmmesso("recinto rifiutato: nel lavoro ci sono troppi file con un nome da chiave "
                                   "(.env, .pem, .key, .p12) per chiuderli tutti; il codice dei modelli non si fa girare")
        return [PROGRAMMA_LINUX, *stanza, "--", *argv]
    raise RecintoMancante(f"recinto mancante: su questo computer ({computer}) il recinto non c'è, "
                          "il codice dei modelli non si fa girare")


def _controlla_lavoro(worktree: Path, casa: Path | None = None) -> None:
    """Il lavoro deve essere una stanza a parte. Se è (o contiene) la casa, la cartella personale,
    una cartella delle chiavi o la radice, oppure sta nella casa fuori da runs/<sessione> e
    work/<tema>, i permessi del lavoro riaprirebbero quello che il recinto chiude."""
    lavoro = _vero(worktree)
    casa = _vero(casa) if casa is not None else casa_della_casa()
    vietate = [casa]
    for c in _case_utente():
        vietate += [c, *(c / nome for nome in CARTELLE_CHIAVI)]
    problema = next((c for c in vietate if lavoro == c or lavoro in c.parents), None)
    problema = problema or next((c for c in vietate[1:] if c.name in CARTELLE_CHIAVI and c in lavoro.parents), None)
    if problema is None and casa in lavoro.parents:
        parti = lavoro.relative_to(casa).parts
        if parti[0] not in ("runs", "work") or len(parti) < 2 or parti[1].startswith("."):
            problema = casa / parti[0]
    if problema is not None:
        raise LavoroNonAmmesso(f"recinto rifiutato: la cartella del lavoro ({lavoro}) tocca {problema}; "
                               "il codice dei modelli gira solo in una cartella di lavoro a parte")


def _stringa(percorso: Path | str) -> str:
    """Un percorso come stringa del profilo, con virgolette e barre rovesciate protette."""
    testo = str(percorso).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{testo}"'


def _vero(percorso: Path | str) -> Path:
    """Il percorso vero (senza link simbolici): il Mac confronta le regole con quello (/tmp → /private/tmp)."""
    return Path(percorso).expanduser().resolve()


def _case_utente() -> list[Path]:
    """La cartella personale, sia da HOME sia dall'elenco utenti (HOME si può cambiare)."""
    case = [Path.home()]
    try:
        case.append(Path(pwd.getpwuid(os.getuid()).pw_dir))
    except KeyError:
        pass
    return list(dict.fromkeys(_vero(c) for c in case))


def fogli_con_chiavi(*case: Path) -> list[Path]:
    """I posti con le chiavi nelle cartelle personali date: l'elenco unico, per ogni recinto (Mac e Linux, O05).

    K97: se uno è un collegamento c'è anche il posto vero, che è quello che il recinto confronta (non se porta a
    /dev/null, come fa chi spegne un foglio: quello serve a tutti). In `.config` sta la
    chiave del Revisore (`.config/ai-house`): non la legge nessun comando nel recinto, comunque sia scritto."""
    posti = [c / nome for c in case for nome in (*CARTELLE_CHIAVI, *ALTRE_CHIAVI)]
    veri = [v for v in map(_vero, posti) if v.is_dir() or v.is_file() or not v.exists()]
    return list(dict.fromkeys([*posti, *veri]))


def _sopra(*percorsi: Path) -> list[Path]:
    """Le cartelle che contengono i percorsi dati, senza doppioni."""
    return list(dict.fromkeys(c for p in percorsi for c in p.parents))


def _sottocartelle(percorsi) -> str:
    return " ".join(f"(subpath {_stringa(p)})" for p in percorsi)


def _letterali(percorsi) -> str:
    return " ".join(f"(literal {_stringa(p)})" for p in percorsi)


def _servizi(nomi) -> str:
    return " ".join(f"(global-name {_stringa(nome)})" for nome in nomi)


def _cartelle_strumenti(percorso: str, case: list[Path]) -> list[Path]:
    """Le cartelle degli strumenti che stanno nel PATH (vedi _strumenti_del_path)."""
    return [cartella for cartella, _ in _strumenti_del_path(percorso, case)]


def _strumenti_del_path(percorso: str, case: list[Path],
                        di_sistema: tuple[str, ...] = CARTELLE_DI_SISTEMA) -> list[tuple[Path, bool]]:
    """Le cartelle degli strumenti che stanno nel PATH: le sole che si riaprono, in sola lettura (K42, K41).

    L'elenco non è scritto a mano: si calcola dal PATH del comando. Per ogni voce si riapre la
    cartella dello strumento, cioè quella che contiene «bin» (~/.nvm/versions/node/v22 per
    ~/.nvm/versions/node/v22/bin: lì accanto ci sono le librerie senza cui non parte). Se «bin»
    sta subito dentro una cartella della cartella personale (~/.orbstack/bin, ~/.cargo/bin) o del
    disco (/opt/bin) si riapre solo «bin»: lì accanto stanno spesso chiavi e impostazioni.
    In più il Python che sta facendo girare la casa, con cui girano anche i controlli nel recinto:
    quando la casa è una copia di lavoro, il suo `.venv` sta nella casa vera, fuori dalla copia.
    Mai le voci relative o vuote, mai una cartella che contiene la cartella personale (la radice,
    /Users), mai la cartella personale intera, mai MAI_RIAPERTE. Le voci che stanno già nelle
    cartelle di sistema (/usr/bin, /bin) non si ripetono.
    Accanto a ogni cartella c'è un sì quando è stata riaperta intera per un «bin» profondo nella
    cartella personale: lì dentro il profilo richiude i nomi delle chiavi (G41).
    `di_sistema` sono le cartelle di sistema del computer: quelle del Mac, o quelle di Linux (O05)."""
    candidate = [(_vero(voce), True) for voce in percorso.split(os.pathsep) if voce.startswith(os.sep)]
    candidate += [(_vero(python), False) for python in (sys.prefix, sys.base_prefix)]
    sistema = [Path(c) for c in di_sistema]
    trovate: dict[Path, bool] = {}
    for cartella, del_path in candidate:
        if any(cartella == c or cartella in c.parents for c in case):
            continue
        if any(cartella == s or s in cartella.parents for s in sistema):
            continue
        casa_utente = next((c for c in case if c in cartella.parents), None)
        parti = cartella.relative_to(casa_utente or cartella.anchor).parts
        if casa_utente is not None and parti[0] in MAI_RIAPERTE:
            continue
        profondo = del_path and cartella.name in CARTELLE_DEI_PROGRAMMI and len(parti) > 2
        if profondo:
            cartella = cartella.parent
        trovate[cartella] = trovate.get(cartella, False) or (profondo and casa_utente is not None)
    return list(trovate.items())


def _regex_di(percorso: Path) -> str:
    """Un percorso scritto come regola a regex del profilo: i segni speciali valgono come lettere."""
    return re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", str(percorso))


def _chiavi_accanto_ai_programmi(cartelle: list[Path]) -> list[str]:
    """G41: nelle cartelle riaperte per un «bin» profondo si richiudono i nomi delle chiavi."""
    nomi = "|".join(NOMI_CHIUSI_ACCANTO_AI_PROGRAMMI)
    sottocartelle = "|".join(CARTELLE_CHIUSE_ACCANTO_AI_PROGRAMMI)
    return [f"(deny file-read* (regex {_stringa(f'^{_regex_di(c)}/(.*/)?({nomi})$')}) "
            f"(regex {_stringa(f'^{_regex_di(c)}/(.*/)?({sottocartelle})(/|$)')}))" for c in cartelle]


def _senza_maiuscole(testo: str) -> str:
    """Una parola come regex che vale con le maiuscole e con le minuscole (pem → [pP][eE][mM])."""
    return "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else c for c in testo)


def _parti_private(casa: Path, altre: list[Path]) -> list[str]:
    """Le parti private di tutte le cartelle della casa (K48). Se la casa che gira è una copia che sta dentro
    una parte privata di un'altra (work/<tema> della casa vera), il suo codice si riapre e si richiudono
    subito le sue parti private: nel profilo vince l'ultima regola."""
    private_altre = [c / nome for c in altre for nome in CASA_PRIVATA]
    righe = [f"(deny file-read* {_sottocartelle(private_altre)})"] if private_altre else []
    if any(p == casa or p in casa.parents for p in private_altre):
        righe.append(f"(allow file-read* {_sottocartelle((casa,))})")
    return [*righe, f"(deny file-read* {_sottocartelle(casa / nome for nome in CASA_PRIVATA)})"]


def _chiavi_della_casa(case: list[Path], strumenti: list[Path], lavoro: Path) -> list[str]:
    """K44: i file .pem, .key e .p12 sotto le cartelle della casa non si leggono. Si riaprono solo quelli
    degli strumenti che stanno nella casa (il Python della casa e le sue librerie: certificati pubblici) e,
    nel lavoro, i .pem delle librerie Python (il .venv del progetto: pip e httpx leggono quello di certifi)."""
    estensioni = "|".join(_senza_maiuscole(e) for e in ESTENSIONI_DELLE_CHIAVI)

    def regole(cartelle):
        return " ".join(f"(regex {_stringa(f'^{_regex_di(c)}/(.*/)?[^/]*\\.({estensioni})$')})" for c in cartelle)

    righe = [f"(deny file-read* {regole(case)})"]
    nella_casa = [s for s in strumenti if any(s == c or c in s.parents for c in case)]
    if nella_casa:
        righe.append(f"(allow file-read* {regole(nella_casa)})")
    certificati = "|".join(_senza_maiuscole(e) for e in CERTIFICATI_DELLE_LIBRERIE)
    librerie = f"^{_regex_di(lavoro)}/(.*/)?{_regex_di(Path(LIBRERIE_PYTHON))}/(.*/)?[^/]*\\.({certificati})$"
    righe.append(f"(allow file-read* (regex {_stringa(librerie)}))")
    return righe


def _impostazioni_homebrew(strumenti: list[Path], impostazioni: Path) -> list[str]:
    """G41: se la cartella di Homebrew è riaperta, delle sue impostazioni si legge solo quello che serve."""
    if not any(impostazioni == s or s in impostazioni.parents for s in strumenti):
        return []
    prefissi = "|".join(re.escape(p) for p in IMPOSTAZIONI_HOMEBREW_APERTE_PER_PREFISSO)
    return [f"(deny file-read* {_sottocartelle((impostazioni,))})",
            f"(allow file-read-metadata {_letterali((impostazioni,))})",
            f"(allow file-read* {_sottocartelle(impostazioni / nome for nome in IMPOSTAZIONI_HOMEBREW_APERTE)} "
            f"(regex {_stringa(f'^{_regex_di(impostazioni)}/({prefissi})[^/]*(/|$)')}))"]


def _profilo_mac(worktree: Path, provvisoria: Path | str, casa_utente: Path | None = None,
                 casa: Path | None = None, scorta: Path | str | None = None,
                 percorso: str | None = None, impostazioni_homebrew: Path = IMPOSTAZIONI_HOMEBREW) -> str:
    """Le regole del recinto del Mac. Si parte da «tutto vietato» e si aprono solo le porte che
    servono (K41). Nel profilo vince l'ultima regola che combacia: per questo la cartella
    personale si chiude prima di riaprire quello che serve, e i divieti sulle parti private,
    sulle chiavi e sui `.env` stanno dopo tutti i permessi. I divieti scritti per nome restano,
    come seconda difesa: se un giorno una porta venisse aperta per sbaglio, loro la richiudono."""
    lavoro = _vero(worktree)
    case = [_vero(casa_utente)] if casa_utente is not None else _case_utente()
    conosciute = case_della_casa(casa, case)  # K48: con la casa data, si parte da lei
    casa = _vero(casa) if casa is not None else casa_della_casa()
    conosciute = list(dict.fromkeys([casa, *conosciute]))
    temp = _vero(provvisoria)
    cache = _vero(cache_controlli.cartella_cache("mypy").parent)
    del_path = _strumenti_del_path(os.environ.get("PATH", "") if percorso is None else percorso, case)
    strumenti = [cartella for cartella, _ in del_path]
    righe = [
        "(version 1)",
        # Tutto vietato: quello che non viene aperto qui sotto, per nome, resta chiuso (K41).
        "(deny default)",
        *OPERAZIONI_DI_BASE,
        *DIVIETI_OLTRE_IL_DEFAULT,
        f"(allow file-read* {_sottocartelle(CARTELLE_DI_SISTEMA)})",
        f"(allow file-read-metadata {_letterali(PASSAGGI_DI_SISTEMA)})",
        *([f"(allow mach-lookup {_servizi(SERVIZI_APERTI)})"] if SERVIZI_APERTI else []),
        # Niente rete: né internet né i servizi accesi sul computer.
        "(deny network*)",
        # Niente citofono verso i programmi del Mac che stanno fuori dal recinto.
        f"(deny mach-lookup {_servizi(SERVIZI_CITOFONO)})",
        f"(deny process-exec {_letterali(PROGRAMMI_CITOFONO)})",
        # Niente lavori affidati al gestore dei servizi del Mac (anche da una copia del suo programma): girerebbero fuori.
        "(deny job-creation)",
        # La cartella personale: tutta chiusa (documenti, scrivania, cronologia, chiavi di ogni programma,
        # ~/Library). Quello che il codice legge può uscire nel risultato delle prove (K42).
        f"(deny file-read* {_sottocartelle(case)})",
        # Si riapre, in sola lettura, solo quello che serve per lavorare: il codice della casa (è già
        # su GitHub; fa girare i controlli e il suo Python) e gli strumenti del PATH.
        f"(allow file-read* {_sottocartelle((casa, *strumenti))})",
        *_impostazioni_homebrew(strumenti, _vero(impostazioni_homebrew)),
        f"(deny file-read* {_sottocartelle(DATI_DEI_SERVIZI)})",
        # Le parti private della casa, di tutte le cartelle della casa che il recinto conosce (K48).
        *_parti_private(casa, conosciute[1:]),
        # Le cartelle provvisorie in comune con i programmi che girano fuori: chiuse (K43). Si vede solo
        # che una cartella c'è (i programmi risalgono il percorso), non cosa contiene.
        f"(deny file-read* {_sottocartelle(PROVVISORIE_COMUNI)})",
        f"(allow file-read-metadata {_sottocartelle(PROVVISORIE_COMUNI)})",
        # Le cartelle sopra il lavoro e sopra la provvisoria esistono e si attraversano (i programmi
        # risalgono il percorso, per esempio per sapere dove si trovano): si vede che ci sono, non cosa contengono.
        f"(allow file-read-metadata {_letterali(_sopra(lavoro, temp, casa, *strumenti))})",
        # La memoria dei controlli (mypy) si legge soltanto: chi la usa ne fa una copia nella provvisoria.
        f"(allow file-read* {_sottocartelle((cache,))})",
        # Si scrive solo nel lavoro e nella provvisoria di questo comando.
        "(deny file-write*)",
        f"(allow file-read* file-write* {_sottocartelle((lavoro, temp))})",
        # La scorta dei pacchetti scaricati dalla casa (in runs/<sessione>): si legge e basta (K40).
        *([f"(allow file-read* {_sottocartelle((_vero(scorta),))})"] if scorta is not None else []),
        f"(allow file-read* file-write* {_letterali(DISPOSITIVI_LETTI_E_SCRITTI)} {_sottocartelle((CANALI_APERTI,))})",
        f"(allow file-read* {_letterali(DISPOSITIVI_SOLO_LETTI)})",
        # La macchina di git del lavoro resta della casa: niente ganci piantati da dentro.
        f"(deny file-write* (subpath {_stringa(lavoro / '.git')}))",
        # I file delle chiavi nelle cartelle della casa (K44), poi le chiavi dell'utente e i file che finiscono
        # in .env: mai, nemmeno dentro le cartelle permesse.
        *_chiavi_della_casa(conosciute, strumenti, lavoro),
        f"(deny file-read* {_sottocartelle(fogli_con_chiavi(*case))})",
        f"(deny file-read* {NOMI_CON_CHIAVI})",
        *_chiavi_accanto_ai_programmi([cartella for cartella, profonda in del_path if profonda]),
    ]
    return "\n".join(righe) + "\n"


# --- O05: il recinto di Linux --------------------------------------------------------------------
# Sul Mac il recinto è un elenco di regole sui nomi. Su Linux è una stanza costruita da zero da `bwrap`:
# dentro c'è solo quello che ci viene messo, il resto del computer non esiste. Le regole sono le stesse
# del Mac e si leggono nello stesso ordine: una mossa che viene dopo copre quella che c'era prima.
# Quello che sul Mac è un divieto per nome (i `.env`, i file delle chiavi) qui è un tappo, messo sopra
# ogni file e ogni cartella con quel nome che c'è nel momento in cui il comando parte.

# Come nasce la stanza: niente rete (nemmeno i servizi accesi sul computer), non si vedono i programmi
# di fuori né la loro memoria in comune, nessun potere, non si costruisce un'altra stanza da dentro,
# il nome del computer è finto, niente terminale di chi chiama, e se chi l'ha lanciata muore si spegne.
STANZA_LINUX = ("--unshare-user", "--unshare-ipc", "--unshare-pid", "--unshare-net", "--unshare-uts",
                "--unshare-cgroup-try", "--disable-userns", "--cap-drop", "ALL", "--hostname", "recinto",
                "--new-session", "--die-with-parent")
# Le cartelle di sistema che si leggono (mai scrivono): i programmi di base e le loro librerie.
CARTELLE_DI_SISTEMA_LINUX = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32")
# Di /etc si leggono solo queste voci: dove sono le librerie, quale programma risponde a un nome (awk, editor),
# i certificati pubblici, il fuso orario, i tipi dei file. Non l'elenco degli utenti, non il nome del computer
# né il suo numero, non le impostazioni dei servizi (lì a volte ci sono chiavi).
IMPOSTAZIONI_LINUX = Path("/etc")
IMPOSTAZIONI_LINUX_APERTE = ("ld.so.cache", "ld.so.conf", "ld.so.conf.d", "alternatives", "ssl", "ca-certificates",
                             "ca-certificates.conf", "pki", "localtime", "timezone", "mime.types")
# Dentro le cartelle di sistema aperte: le chiavi private dei certificati e i dati dei servizi installati a mano.
CHIUSE_NEL_SISTEMA_LINUX = ("/etc/ssl/private", "/etc/pki/tls/private", "/usr/local/var")
# Le cartelle provvisorie in comune con il resto del computer (K43), come PROVVISORIE_COMUNI sul Mac.
# (I nomi sono composti da pezzi per lo stesso motivo: qui nessuno ci scrive.)
PROVVISORIE_COMUNI_LINUX = tuple(os.sep + pezzo for pezzo in ("tmp", "var/tmp"))
# La memoria in comune fra i programmi del comando (i semafori di Python): nuova, vuota e piccola.
# (Anche questo nome è composto da pezzi: la casa non ci scrive, ci monta sopra una cartella vuota solo del comando.)
MEMORIA_DEL_COMANDO = os.sep + "/".join(("dev", "shm"))
MEMORIA_DEL_COMANDO_BYTE = 64 * 1024 * 1024
# Le mosse si passano a `bwrap` come parole del comando, e Linux ne accetta fino a due milioni di lettere,
# ambiente compreso. Ogni file chiuso per nome è una mossa in più: oltre questo peso il recinto rifiuta
# (qualche migliaio di file con un nome da chiave), invece di partire lasciandone aperto qualcuno.
# `bwrap` poi ha un limite suo, più stretto: 9.000 parole in tutto (provato: a 9.005 si ferma con
# «Exceeded maximum number of arguments 9000»). Un file chiuso sono 3 parole, una cartella 6.
MOSSE_LINUX_BYTE = 1_000_000
MOSSE_LINUX_PAROLE = 8_000
# Una cartella con un percorso più lungo di così si chiude tutta, senza guardarci dentro: Linux non apre
# i percorsi oltre le 4.096 lettere, e `bwrap` deve poterci arrivare per metterci il tappo.
PERCORSO_LINUX_BYTE = 2_000
# Quanto aspetta un comando che trova il suo lavoro occupato da un altro comando nel recinto, e ogni quanto riprova.
ATTESA_DEL_LAVORO_SECONDI = 3600
PASSO_DELL_ATTESA_SECONDI = 0.2
# Dopo quanto chi aspetta lo scrive: se no sembra bloccato, e può aspettare fino a un'ora.
SILENZIO_DELL_ATTESA_SECONDI = 5
# Quanti collegamenti in fila si seguono al massimo (due che si rimandano l'un l'altro non finiscono mai).
PASSI_DI_COLLEGAMENTO = 40
# Una cartella svuotata si attraversa (dentro si riapre il lavoro) ma non si elenca: come sul Mac,
# «si vede che c'è, non cosa contiene».
SOLO_PASSAGGIO = "0111"
SOLA_LETTURA = "0555"
# Come comincia il foglio `.git` di una copia di lavoro: dopo c'è il posto della macchina di git vera.
FOGLIO_DI_GIT = "gitdir:"
# I fogli dove git scrive l'indirizzo del progetto così com'è, chiave compresa (provato: nel registro e in FETCH_HEAD
# la toglie da solo). Nella stanza si leggono, perché senza `config` git non parte.
IMPOSTAZIONI_DI_GIT = ("config", "config.worktree", "worktrees/*/config.worktree", "modules/**/config")
# Una chiave lì dentro (O05b, O05c). Dovunque nel foglio, commenti compresi: un indirizzo con la parola segreta
# («https://nome:<chiave>@sito») o con una chiave dopo il «?», una parola che comincia come le chiavi dei siti più usati,
# `sshpass -p`. Un nome da solo («ssh://git@github.com») non è una chiave, nemmeno se è lungo: vedi `_forma_di_chiave`.
# Le ricerche qui sotto non tornano mai indietro sullo stesso testo: una riga lunghissima, fatta apposta, non le rallenta.
_CHI_ENTRA = re.compile(r"\w://([^\s/@\"']*)@")
_DUE_PUNTI = re.compile(r":|%3a", re.IGNORECASE)
_DOPO_LA_DOMANDA = re.compile(r"[?&]([\w.-]*)=(?![&$%<]|$)")
_NOMI_DOPO_LA_DOMANDA = ("token", "key", "password", "passwd", "secret", "signature", "auth")
_CHIAVE_DI_UN_SITO = re.compile(r"\b(?:gh[pousr]_|github_pat_|glpat-|npm_|ATBB|ATATT)[A-Za-z0-9_-]{12,}")
_CHIAVE_PER_SSHPASS = re.compile(r"\bsshpass\s+(?:-[ev]\s+)*-p\s*[\"'\\]*[^\s\"'\\$`%<]")
# Solo al suo posto: una riga «nome = valore» delle impostazioni (non una scorciatoia di `[alias]`, non una descrizione)…
_TITOLO_DI_SEZIONE = re.compile(r"\s*\[[^\]\"]*(?:\"(?:[^\"\\]|\\.)*\"\s*)?\]")
_INIZIO_DI_SEZIONE = re.compile(r"\s*\[\s*([\w.-]+)\s*[\"\]]")
_NOME_DI_IMPOSTAZIONE = re.compile(r"[A-Za-z][\w-]*")
_NOME_DI_PAROLA_SEGRETA = re.compile(r"(?:(?<!ask)pass|passwd|password|passphrase|token|secret|api-?key)$", re.IGNORECASE)
_NON_E_UNA_PAROLA_SEGRETA = re.compile(r"[\"'\\]*(?:$|[$!#;]|(?:true|false|yes|no|on|off)[\"']?\s*(?:[#;]|$))", re.IGNORECASE)
_INTESTAZIONE_CON_CHIAVE = re.compile(r"auth|token|cookie|key|secret|passw", re.IGNORECASE)
# …un comando che scrive la parola segreta («password=<chiave>»), un indirizzo scritto «nome:<chiave>@sito:cartella».
_COMANDO_CON_CHIAVE = re.compile(r"(?:pass|passwd|password|token|secret)\s*=[\s\"'\\]*[^\s\"'\\$;%`<]", re.IGNORECASE)
_INDIRIZZO_CORTO_CON_CHIAVE = re.compile(r"[\"']?[^\s/@:\"']+:[^\s/@\"']+@[^\s/:@\"']+:")
# …ma non dove git scrive nomi di rami e descrizioni: lì «pass=» o «token =» sono parole qualunque.
_TESTO_LIBERO = re.compile(r"\s*description\s*=|[^=]*=\s*[\"+]*refs/", re.IGNORECASE)
# Una chiave è lunga e mescola lettere grandi, piccole e numeri; un nome, anche lungo, è fatto di parole.
_CHIAVE_LUNGA_ALMENO = 20
# Venti segni o più, trattini compresi, sono un nome solo se ogni pezzo è fatto di parole («rossi», «IT», «2024», «3d»); un
# pezzo già lungo da solo, solo se le parole si vedono dalle maiuscole («MarioRossiSviluppatore2024»). Se no, da fuori è
# uguale a una chiave e nel dubbio il recinto si ferma, anche se è un nome (O05d, scritto nella guida).
_FRA_LE_PAROLE = re.compile(r"%[0-9A-Fa-f]{2}|[^A-Za-z0-9]")
_PAROLE = re.compile(r"(?:[A-Z]?[a-z]+\d*(?:[A-Z][a-z]+\d*)*|[A-Z]+\d*|\d+[a-z]?)?")
_PAROLE_ATTACCATE = re.compile(r"[A-Z]?[a-z]+\d*(?:[A-Z][a-z]+\d*)+")
# I pezzi con cui git legge un foglio: un segno dopo «\\», le virgolette, l'inizio di una nota, l'a capo, tutto il resto.
_PEZZI_DI_GIT = re.compile(r"\\[\s\S]|[\\\"#;\n]|[^\\\"#;\n]+")
# Altri fogli che le impostazioni di git nominano e che possono avere dentro una chiave (provato con git 2.43): quello
# dove `credential-store` la scrive, e un altro foglio di impostazioni.
_FOGLIO_DELLE_CREDENZIALI = re.compile(r"\s--file(?:=|\s+)[\"'\\]*([^\s\"'\\;]+)")
# I nomi dei file con le chiavi (NOMI_CON_CHIAVI) come li legge Linux. Senza guardare le maiuscole: il disco
# del Mac non le distingue e lì `TELEGRAM.ENV` è già chiuso, quello di Linux le distingue (K83).
_NOMI_CON_CHIAVI_LINUX = "|".join(re.findall(r'#"([^"]*)"', NOMI_CON_CHIAVI))
# Per fare in fretta: solo le voci con un nome così possono essere chiuse da una regola sui nomi
# (`_forse_una_chiave`). Tre sguardi separati, ognuno con il suo inizio e la sua fine scritti chiari:
# come comincia il nome, il nome intero, come finisce.
_COMINCIA_DA_CHIAVE = re.compile(r"^(?:\.env|credentials)", re.IGNORECASE)
_NOME_DA_CHIAVE = re.compile(r"^(?:\.npmrc|\.netrc|\.ssh|\.aws|gh)$", re.IGNORECASE)
_FINISCE_DA_CHIAVE = re.compile(r"\.(?:env|pem|key|p12)$", re.IGNORECASE)
_LINUX_PARTE: set[str] = set()  # i programmi del recinto già provati su questo computer (solo quelli che partono)


def _sistema_linux(cartelle=CARTELLE_DI_SISTEMA_LINUX, impostazioni: Path = IMPOSTAZIONI_LINUX) -> list[str]:
    """Le mosse che mettono nella stanza il sistema: programmi e librerie in sola lettura, le poche voci
    di /etc, i programmi accesi dentro la stanza (/proc) e i soli dispositivi innocui (/dev)."""
    mosse: list[str] = []
    for cartella in cartelle:
        if os.path.islink(cartella):  # su Ubuntu /bin è un rinvio a usr/bin: si rifà uguale
            mosse += ["--symlink", os.readlink(cartella), cartella]
        elif os.path.isdir(cartella):
            mosse += ["--ro-bind", cartella, cartella]
    for nome in IMPOSTAZIONI_LINUX_APERTE:
        mosse += ["--ro-bind-try", str(impostazioni / nome), str(impostazioni / nome)]
    return [*mosse, "--proc", "/proc", "--dev", "/dev",
            "--perms", "1777", "--size", str(MEMORIA_DEL_COMANDO_BYTE), "--tmpfs", MEMORIA_DEL_COMANDO]


def _manca_su_linux(esegui=subprocess.run) -> str | None:
    """Perché su questo Linux il recinto non può partire; None se parte.

    Non basta che `bwrap` ci sia: su Ubuntu 24.04 AppArmor non lascia costruire la stanza a un utente
    normale finché non gli si dà il permesso (docs/guida/recinto.md). Per questo si prova a chiuderne una
    vuota: se non parte, la casa si ferma con il motivo scritto invece di far cadere ogni comando."""
    if PROGRAMMA_LINUX in _LINUX_PARTE:
        return None
    if not os.path.exists(PROGRAMMA_LINUX):
        return f"{PROGRAMMA_LINUX} non c'è (si installa con: sudo apt-get install bubblewrap)"
    prova = [PROGRAMMA_LINUX, *STANZA_LINUX, *_sistema_linux(), "--remount-ro", "/", "--", "/bin/sh", "-c", ":"]
    try:
        esito = esegui(prova, capture_output=True, text=True, timeout=60, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as errore:
        return f"{PROGRAMMA_LINUX} non parte ({errore})"
    if esito.returncode != 0:
        motivo = (esito.stderr.strip().splitlines() or [f"uscita {esito.returncode}"])[-1]
        return (f"{PROGRAMMA_LINUX} c'è ma il sistema non gli lascia chiudere la stanza ({motivo}); "
                "su Ubuntu di solito manca il permesso di AppArmor: vedi docs/guida/recinto.md")
    _LINUX_PARTE.add(PROGRAMMA_LINUX)
    return None


def _tappo() -> Path:
    """Il file vuoto e chiuso a tutti che il recinto di Linux mette sopra ogni file da non leggere.

    Sta accanto alle provvisorie, dove nessun lavoro arriva; nella stanza è di sola lettura, quindi da
    dentro non si riapre nemmeno cambiandogli i permessi."""
    tappo = cartella_provvisorie() / ".chiuso"
    tappo.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(tappo, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0))
    except FileExistsError:
        pass  # c'è già, anche se lo ha appena creato un altro comando partito insieme
    os.chmod(tappo, 0)
    return tappo


class _Stanza:
    """Le mosse con cui `bwrap` costruisce la stanza, in fila. Tiene a mente che cosa si vede dentro:
    per ogni percorso decide l'ultima mossa che lo copre, come nel profilo del Mac vince l'ultima regola."""

    def __init__(self) -> None:
        self.mosse: list[str] = []
        self.posti: list[tuple[Path, bool]] = []  # (dove, si vede quello che c'è sul disco)
        self.radici: list[Path] = []  # le cartelle aperte dove cercare i nomi delle chiavi
        self.svuotate: list[Path] = []
        self.collegati: set[Path] = set()
        self._ultima_mossa: dict[Path, int] = {}  # per ogni posto, il numero della sua ultima mossa
        self._contate = 0

    def apri(self, cartella: Path, scrivibile: bool = False) -> None:
        """La cartella vera, al suo posto: di sola lettura, o anche da scrivere."""
        self.mosse += ["--bind" if scrivibile else "--ro-bind", str(cartella), str(cartella)]
        self.posti.append((cartella, True))
        self.radici.append(cartella)

    def svuota(self, cartella: Path, permessi: str = SOLO_PASSAGGIO) -> None:
        """Una cartella vuota al posto di quella vera. Dentro si può riaprire altro con le mosse dopo."""
        self.mosse += ["--perms", permessi, "--tmpfs", str(cartella)]
        self.posti.append((cartella, False))
        self.svuotate.append(cartella)

    def collega(self, percorso: Path | str) -> None:
        """Rifà nella stanza i collegamenti che portano a `percorso`, quando arrivano a qualcosa che si vede.

        Sul Mac il recinto guarda solo dove un collegamento arriva. Qui la stanza nasce vuota: se il
        collegamento sta in una cartella chiusa (un Python messo nella cartella personale, con il nome corto
        che porta alla versione vera) dentro non c'è, e il programma non si trova. Si rifà solo il nome:
        un collegamento non apre niente che non sia già aperto."""
        if not self.si_vede(_vero(percorso)):
            return
        for dove, porta in _collegamenti_verso(percorso):
            if not self.si_vede(dove) and dove not in self.collegati:
                self.mosse += ["--symlink", porta, str(dove)]
                self.collegati.add(dove)

    def tappa(self, file: Path) -> None:
        """Un tappo sopra un file: resta il nome, il contenuto non si legge."""
        self.mosse += ["--ro-bind", str(_tappo()), str(file)]
        self.posti.append((file, False))

    def _ultimo(self, percorso: Path) -> int:
        """Il numero dell'ultima mossa che copre il percorso (-1: nessuna, nella stanza non c'è)."""
        # Con migliaia di tappi rileggere ogni volta tutta la fila costa minuti: si tiene il conto per posto.
        for i in range(self._contate, len(self.posti)):
            self._ultima_mossa[self.posti[i][0]] = i
        self._contate = len(self.posti)
        return max((self._ultima_mossa.get(posto, -1) for posto in (percorso, *percorso.parents)), default=-1)

    def si_vede(self, percorso: Path) -> bool:
        ultimo = self._ultimo(percorso)
        return ultimo >= 0 and self.posti[ultimo][1]

    def _sta_sopra(self, percorso: Path) -> bool:
        """Il percorso è una cartella di passaggio verso qualcosa che si vede."""
        return any(aperto and percorso in posto.parents and self.si_vede(posto) for posto, aperto in self.posti)

    def nascondi(self, percorso: Path) -> None:
        """Chiude un posto se nella stanza c'è: una cartella si svuota, un file prende il tappo.
        Un collegamento non si copre: si chiude il posto vero a cui porta (chi chiama passa anche quello)."""
        tipo = _tipo(percorso)
        if self.si_vede(percorso) and tipo != "collegamento":
            if tipo == "cartella":
                self.svuota(percorso)
            elif tipo == "file":
                self.tappa(percorso)
        elif self._sta_sopra(percorso):
            self.svuota(percorso)

    def chiudi_i_nomi(self, chiuso) -> None:
        """Mette un tappo su ogni file e svuota ogni cartella che `chiuso` (una regola sui nomi) vieta,
        cercando in tutto quello che nella stanza si vede. I collegamenti non si seguono.
        Se un posto vietato non si riesce a chiudere, il recinto rifiuta: mai partire lasciandolo aperto."""
        coperti = {str(posto) for posto, _ in self.posti}
        for radice in dict.fromkeys(r for r in self.radici if self.si_vede(r)):
            for voce in _voci_chiuse(radice, coperti, chiuso):
                self.nascondi(voce)
                if self.si_vede(voce):
                    raise LavoroNonAmmesso(f"recinto rifiutato: non riesco a chiudere {str(voce)[:200]}; "
                                           "il codice dei modelli non si fa girare")

    def fine(self) -> list[str]:
        """Tutte le mosse. In fondo: le cartelle svuotate, /dev e la radice diventano di sola lettura,
        così si scrive solo nel lavoro e nella provvisoria."""
        svuotate = set(self.svuotate)
        ferme = [cartella for i, (cartella, aperto) in enumerate(self.posti)
                 if not aperto and cartella in svuotate and self._ultimo(cartella) == i]
        return [*self.mosse, *(pezzo for cartella in ferme for pezzo in ("--remount-ro", str(cartella))),
                "--remount-ro", "/dev", "--remount-ro", "/"]


def _tipo(percorso: Path) -> str:
    """Che cosa c'è in quel posto: «cartella», «file», «collegamento», «altro»; vuoto se non c'è o non si può guardare."""
    try:
        modo = os.lstat(percorso).st_mode
    except (OSError, ValueError):
        return ""
    if stat.S_ISLNK(modo):
        return "collegamento"
    return "cartella" if stat.S_ISDIR(modo) else "file" if stat.S_ISREG(modo) else "altro"


def _collegamenti_verso(percorso: Path | str) -> list[tuple[Path, str]]:
    """I collegamenti che si attraversano per arrivare a `percorso`, in fila: (dove sta, dove porta)."""
    trovati: list[tuple[Path, str]] = []
    attuale: Path | None = Path(os.path.abspath(percorso))
    while attuale is not None and len(trovati) < PASSI_DI_COLLEGAMENTO:
        arrivo, attuale = attuale, None
        for pezzo in [*reversed(arrivo.parents), arrivo]:
            if pezzo.is_symlink():
                porta = os.readlink(pezzo)
                trovati.append((pezzo, porta))
                attuale = Path(os.path.normpath(pezzo.parent / porta / arrivo.relative_to(pezzo)))
                break
    return trovati


def _forse_una_chiave(nome: str) -> bool:
    """Il primo sguardo, veloce, sul solo nome di una voce: può essere chiusa da una regola sui nomi?"""
    return bool(_COMINCIA_DA_CHIAVE.search(nome) or _NOME_DA_CHIAVE.search(nome) or _FINISCE_DA_CHIAVE.search(nome))


def _voci_di(cartella: str) -> list[os.DirEntry] | None:
    """Le voci di una cartella. Vuoto se non c'è più o non è una cartella. None se non si può guardare
    tutta: mancano i permessi, il percorso è troppo lungo, o di una voce non si riesce a sapere che cos'è."""
    try:
        if not stat.S_ISDIR(os.lstat(cartella).st_mode):
            return []
        if len(os.fsencode(cartella)) > PERCORSO_LINUX_BYTE or not os.access(cartella, os.R_OK | os.X_OK):
            return None
        voci = list(os.scandir(cartella))
        for voce in voci:
            voce.is_dir(follow_symlinks=False)  # dove il disco non dice il tipo, lo chiede adesso: se non può, si sa qui
        return voci
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError:
        return None


def _voci_chiuse(radice: Path, coperti: set[str], chiuso) -> Iterator[Path]:
    """I file e le cartelle sotto `radice` che la regola `chiuso` vieta. Non entra in quelle chiuse,
    in quelle già coperte da un'altra mossa e nei collegamenti.

    Una cartella che non si può guardare è vietata tutta. Nel lavoro le cartelle sono del comando: uno le
    chiude (`chmod 000`), o le mette così in fondo che il percorso non si legge più, e la ricerca non vede
    le chiavi che ci sono dentro; il comando dopo se le riapre e le legge. Così invece trova una cartella vuota."""
    da_guardare = [str(radice)]
    while da_guardare:
        cartella_ora = da_guardare.pop()
        voci = _voci_di(cartella_ora)
        if voci is None:
            yield Path(cartella_ora)
            continue
        for voce in voci:
            cartella = voce.is_dir(follow_symlinks=False)
            if voce.path in coperti or not (cartella or voce.is_file(follow_symlinks=False)):
                continue
            if _forse_una_chiave(voce.name) and chiuso(voce.path):
                yield Path(voce.path)
            elif cartella:
                da_guardare.append(voce.path)


def _regola_dei_nomi(conosciute: list[Path], del_path: list[tuple[Path, bool]], lavoro: Path):
    """Le regole sui nomi del profilo del Mac, per Linux: dice se un percorso è chiuso. Nello stesso ordine:
    i file delle chiavi nelle cartelle della casa (K44), meno i certificati pubblici degli strumenti della casa
    e delle librerie Python del lavoro; poi, senza eccezioni, i nomi con le chiavi (K83) e quelli accanto ai
    programmi riaperti nella cartella personale (G41). Mai guardando le maiuscole."""
    strumenti = [cartella for cartella, _ in del_path]
    profonde = [cartella for cartella, profonda in del_path if profonda]
    nella_casa = [s for s in strumenti if any(s == c or c in s.parents for c in conosciute)]
    estensioni = "|".join(ESTENSIONI_DELLE_CHIAVI)
    certificati = "|".join(CERTIFICATI_DELLE_LIBRERIE)

    def sotto(cartelle, coda: str) -> list[str]:
        return [f"^{re.escape(str(c))}/(.*/)?{coda}" for c in cartelle]

    def insieme(regole: list[str]):
        return re.compile("|".join(regole) or r"(?!)", re.IGNORECASE | re.DOTALL)  # il punto vale anche per un «a capo»

    della_casa = insieme(sotto(conosciute, rf"[^/]*\.({estensioni})$"))
    riaperte = insieme([*sotto(nella_casa, rf"[^/]*\.({estensioni})$"),
                        *sotto([lavoro], rf"{re.escape(LIBRERIE_PYTHON)}/(.*/)?[^/]*\.({certificati})$")])
    sempre = insieme([_NOMI_CON_CHIAVI_LINUX,
                      *sotto(profonde, f"({'|'.join(NOMI_CHIUSI_ACCANTO_AI_PROGRAMMI)})$"),
                      *sotto(profonde, f"({'|'.join(CARTELLE_CHIUSE_ACCANTO_AI_PROGRAMMI)})$")])

    def chiuso(percorso: str) -> bool:
        return bool(sempre.search(percorso) or (della_casa.search(percorso) and not riaperte.search(percorso)))
    return chiuso


def _git_del_lavoro(stanza: _Stanza, lavoro: Path) -> None:
    """La macchina di git del lavoro resta della casa: niente ganci piantati da dentro. Se c'è, è di sola
    lettura. Se manca, al suo posto c'è una cartella vuota e ferma (un segnaposto che `chiuso` toglie alla
    fine): così da dentro non ne nasce una nuova, che la casa poi userebbe fuori dal recinto."""
    git = lavoro / ".git"
    if git.is_symlink():
        raise LavoroNonAmmesso(f"recinto rifiutato: la macchina di git del lavoro ({git}) è un collegamento; "
                               "il codice dei modelli gira solo in una cartella di lavoro a parte")
    if git.exists():
        stanza.apri(git)
        progetto = _git_del_progetto(lavoro)
        if progetto is not None and not stanza.si_vede(progetto):
            stanza.apri(progetto)
    else:
        stanza.svuota(git, SOLA_LETTURA)


def _git_del_progetto(lavoro: Path) -> Path | None:
    """Per una copia di lavoro fatta con `git worktree` (così le fa la casa): la macchina di git vera sta nel
    progetto, e nel lavoro `.git` è solo un foglio che dice dove. Dà la cartella `.git` del progetto, da aprire
    in sola lettura: senza, nella stanza git non sa dire che cosa è cambiato e i controlli della casa si fermano.

    Del foglio non ci si fida da solo (sta nel lavoro): la cartella si apre solo se è lei a rimandare a questo
    lavoro, con il suo foglio `gitdir` che git scrive quando crea la copia. Chi non può già scrivere lì dentro
    non può farla aprire. Si apre solo `.git`: i file del progetto restano fuori dalla stanza."""
    foglio = lavoro / ".git"
    try:
        if not foglio.is_file():
            return None
        riga = foglio.read_text(encoding="utf-8")[:4096].strip()
        if not riga.startswith(FOGLIO_DI_GIT):
            return None
        sua = _vero(lavoro / riga[len(FOGLIO_DI_GIT):].strip())
        ritorno = _vero(sua / (sua / "gitdir").read_text(encoding="utf-8")[:4096].strip())
        progetto = _vero(sua / (sua / "commondir").read_text(encoding="utf-8")[:4096].strip())
    except (OSError, ValueError):
        return None
    vera = progetto.name == ".git" and sua.parent == progetto / "worktrees" and (progetto / "objects").is_dir()
    return progetto if vera and ritorno == foglio else None


def _forma_di_chiave(parola: str) -> bool:
    """Vero se la parola ha la forma di una chiave: almeno venti segni, trattini compresi, che non sembrano parole.
    `mario-rossi-sviluppatore-2024` cambia genere poche volte: è un nome. Una chiave cambia quasi a ogni segno, o almeno
    quattro volte fra numeri e lettere, o ha un pezzo che non è fatto di parole (`_PAROLE`, `_PAROLE_ATTACCATE`)."""
    if len(parola) < _CHIAVE_LUNGA_ALMENO:
        return False
    for pezzo in _FRA_LE_PAROLE.split(parola):
        if not (_PAROLE if len(pezzo) < _CHIAVE_LUNGA_ALMENO else _PAROLE_ATTACCATE).fullmatch(pezzo):
            return True
    segni = re.sub(r"[^A-Za-z0-9]", "", parola)
    generi = ["numero" if s.isdigit() else "grande" if s.isupper() else "piccola" for s in segni]
    cambi = sum(prima != dopo for prima, dopo in itertools.pairwise(generi))
    fra_numeri_e_lettere = sum((prima == "numero") != (dopo == "numero") for prima, dopo in itertools.pairwise(generi))
    return len(segni) >= _CHIAVE_LUNGA_ALMENO and (cambi * 4 >= len(segni) or fra_numeri_e_lettere >= 4)


def _chiave_in_un_indirizzo(riga: str) -> bool:
    """Vero se nella riga c'è un indirizzo con una chiave: «https://nome:<chiave>@sito», una chiave al posto del nome,
    o una chiave dopo il «?»."""
    for chi in _CHI_ENTRA.findall(riga):
        if any(_DUE_PUNTI.split(chi, maxsplit=1)[1:]) or _forma_di_chiave(chi):  # anche «https://<chiave>:@sito» (O05d)
            return True
    for parola in re.split(r"[\s\"']", riga):
        if any(nome.lower().endswith(_NOMI_DOPO_LA_DOMANDA) for nome in _DOPO_LA_DOMANDA.findall(parola.partition("://")[2])):
            return True
    return False


def _impostazione(riga: str) -> tuple[str, str] | None:
    """Il nome (senza maiuscole) e il valore di una riga «nome = valore», anche dopo il titolo di una sezione, o più d'uno."""
    riga = riga.strip()
    inizio = 0
    while titolo := _TITOLO_DI_SEZIONE.match(riga, inizio):
        inizio = titolo.end()
    nome, uguale, valore = riga[inizio:].partition("=")
    nome = nome.strip()
    return (nome.lower(), valore.strip()) if uguale and _NOME_DI_IMPOSTAZIONE.fullmatch(nome) else None


def _chiave_nella_riga(riga: str, sezione: str) -> str | None:
    """Che tipo di chiave c'è in una riga delle impostazioni di git, a parole; None se non ce n'è."""
    if _chiave_in_un_indirizzo(riga):
        return "una chiave in un indirizzo"
    if _CHIAVE_DI_UN_SITO.search(riga):
        return "una parola che ha la forma di una chiave"
    if _CHIAVE_PER_SSHPASS.search(riga):
        return "una password in un comando"
    impostazione = _impostazione(riga)
    if impostazione is None or _TESTO_LIBERO.match(riga):
        return None
    nome, valore = impostazione
    if nome == "extraheader" and _INTESTAZIONE_CON_CHIAVE.search(valore):
        return "l'intestazione con cui si entra in un sito"
    if nome in ("url", "pushurl") and _INDIRIZZO_CORTO_CON_CHIAVE.match(valore):
        return "una chiave in un indirizzo"
    if sezione != "alias" and _NOME_DI_PAROLA_SEGRETA.search(nome) and not _NON_E_UNA_PAROLA_SEGRETA.match(valore):
        return "una parola segreta"
    return "una password in un comando" if _COMANDO_CON_CHIAVE.search(valore) else None


def _ultima_sezione(riga: str, prima: str) -> str:
    """La sezione che vale dopo questa riga, come per git: con più titoli in fila («[alias] [sendemail]») è l'ultimo."""
    inizio = 0
    while intero := _TITOLO_DI_SEZIONE.match(riga, inizio):
        titolo = _INIZIO_DI_SEZIONE.match(riga, inizio)
        prima = titolo[1].lower() if titolo else prima
        inizio = intero.end()
    return prima


def _righe_unite_da_git(testo: str) -> Iterator[tuple[int, str]]:
    """Le righe come le unisce git (O05d), con il numero della prima: una «\\» in fondo continua la riga, ma non dentro una
    nota e non se è una barra vera («\\\\»). Serve quando sotto una nota che finisce con «\\» c'è un'altra riga spezzata."""
    riga, numero, inizio, virgolette, nota = "", 1, 1, False, False
    for pezzo in [*_PEZZI_DI_GIT.findall(testo), "\n"]:
        numero += pezzo.count("\n")
        if pezzo == "\n" or (nota and pezzo == "\\\n"):
            yield inizio, riga
            riga, inizio, virgolette, nota = "", numero, False, False
        elif pezzo != "\\\n":
            riga += pezzo
            virgolette ^= pezzo == '"' and not nota
            nota |= pezzo in "#;" and not virgolette


def _righe_di_git(foglio: Path) -> list[tuple[int, str, str]]:
    """Le righe di un foglio di impostazioni di git: numero, sezione (senza maiuscole) e testo. Una riga spezzata con «\\»
    è una riga sola, ma si guarda anche a pezzi: dopo un commento o una barra vera («\\\\») per git non continua.
    Un foglio che non si apre non ha righe: nella stanza, dove è di sola lettura, non si apre nemmeno."""
    try:
        testo = foglio.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    testo = testo.replace("\r\n", "\n")
    righe: list[tuple[int, str, str]] = []
    sezione, numero = "", 1
    for riga in re.split(r"(?<!\\)\n", testo):
        pezzi = riga.split("\n")
        for posto, pezzo in enumerate(pezzi):
            titolo = _INIZIO_DI_SEZIONE.match(pezzo)
            sezione = titolo[1].lower() if titolo else sezione
            righe.append((numero + posto, sezione, pezzo))
        if len(pezzi) > 1:  # la riga intera viene dopo: se la chiave sta in un pezzo solo, il numero è quello del pezzo
            righe.append((numero, sezione, riga.replace("\\\n", "")))
        numero += len(pezzi)
    sezione = ""
    for numero, riga in _righe_unite_da_git(testo):  # in più, mai al posto delle altre: dove le due letture non sono uguali
        sezione = _ultima_sezione(riga, sezione)
        righe.append((numero, sezione, riga))
    return righe


def _fogli_nominati(foglio: Path, partenze: tuple[Path, ...]) -> list[Path]:
    """Gli altri fogli che un foglio di impostazioni nomina: `credential.helper = store --file=…` e `include.path = …`.
    Un percorso corto parte dal foglio stesso o dalla cartella dove gira git: si guardano tutti i posti possibili."""
    nomi = []
    for _, sezione, riga in _righe_di_git(foglio):
        nomi += _FOGLIO_DELLE_CREDENZIALI.findall(riga) if "store" in riga else []
        impostazione = _impostazione(riga)
        if sezione in ("include", "includeif") and impostazione and impostazione[0] == "path":
            nomi.append(re.split(r"\s[#;]", impostazione[1])[0].strip().strip('"'))
    return [_vero(partenza / os.path.expanduser(nome)) for nome in nomi if "\0" not in nome for partenza in (foglio.parent, *partenze)]


def chiavi_per_git(git: Path, *partenze: Path) -> dict[Path, str]:
    """I fogli con dentro una chiave che si raggiungono da una cartella `.git`: le sue impostazioni e i fogli che nominano.
    Per ognuno dice in quale riga sta e che cos'è, mai la chiave. `partenze`: le cartelle dove git viene lanciato."""
    da_guardare = [foglio for modello in IMPOSTAZIONI_DI_GIT for foglio in sorted(git.glob(modello))]
    trovati: dict[Path, str] = {}
    visti: set[Path] = set()
    while da_guardare:
        foglio = da_guardare.pop(0)
        if foglio in visti or not foglio.is_file():
            continue
        visti.add(foglio)
        for numero, sezione, riga in _righe_di_git(foglio):
            che_cosa = _chiave_nella_riga(riga, sezione)
            if che_cosa:
                trovati[foglio] = f"alla riga {numero} c'è {che_cosa}"
                break
        da_guardare += _fogli_nominati(foglio, (git.parent, *partenze))
    return trovati


def _niente_chiavi_per_git(stanza: _Stanza, case: list[Path], lavoro: Path) -> None:
    """O05b: se in una macchina di git che nella stanza si legge c'è una chiave, il recinto rifiuta e dice come toglierla.
    Il foglio non si può coprire con un tappo: senza, nella stanza git non parte e i controlli della casa si fermano."""
    for git in dict.fromkeys([lavoro / ".git", _git_del_progetto(lavoro), *(c / ".git" for c in case)]):
        for foglio, dove in chiavi_per_git(git, lavoro).items() if git is not None else ():
            if stanza.si_vede(foglio):
                raise LavoroNonAmmesso(f"recinto rifiutato: in {foglio}, {dove}, e il codice dei modelli la leggerebbe. Toglila da lì "
                                       "(se è nell'indirizzo del progetto: «git remote set-url origin <indirizzo senza chiave>»), "
                                       "poi cambiala sul sito: è rimasta scritta in chiaro")


def _personale_e_strumenti(stanza: _Stanza, case: list[Path], strumenti: list[Path]) -> None:
    """Le parti chiuse del sistema e la cartella personale, tutta chiusa (K42); poi si riaprono, in sola
    lettura, gli strumenti del PATH."""
    for chiusa in CHIUSE_NEL_SISTEMA_LINUX:
        if os.path.isdir(chiusa):
            stanza.svuota(Path(chiusa))
    for casa_personale in case:
        if casa_personale != Path(casa_personale.anchor) and casa_personale.is_dir():
            stanza.svuota(casa_personale)
    for strumento in strumenti:
        stanza.apri(strumento)


def _codice_della_casa(stanza: _Stanza, casa: Path, altre: list[Path]) -> None:
    """Le parti private delle altre cartelle della casa (K48), poi il codice della casa e le sue parti private."""
    for privata in (c / nome for c in altre for nome in CASA_PRIVATA):
        stanza.nascondi(privata)
        stanza.nascondi(_vero(privata))
    if casa.is_dir():
        stanza.apri(casa)
    for privata in (casa / nome for nome in CASA_PRIVATA):
        stanza.nascondi(privata)
        stanza.nascondi(_vero(privata))


def _stanza_linux(worktree: Path, provvisoria: Path | str, casa_utente: Path | None = None,
                  casa: Path | None = None, scorta: Path | str | None = None,
                  percorso: str | None = None) -> list[str]:
    """Le mosse di `bwrap` per il recinto di Linux: le stesse regole di `_profilo_mac`, nello stesso ordine.
    La stanza nasce vuota («tutto vietato», K41) e ci entra solo quello che serve per lavorare."""
    lavoro = _vero(worktree)
    if not os.access(lavoro, os.R_OK | os.W_OK | os.X_OK):
        raise LavoroNonAmmesso(f"recinto rifiutato: la cartella del lavoro ({lavoro}) non c'è o non si può aprire "
                               "e scrivere; il codice dei modelli non si fa girare")
    case = [_vero(casa_utente)] if casa_utente is not None else _case_utente()
    conosciute = case_della_casa(casa, case)  # K48: con la casa data, si parte da lei
    casa = _vero(casa) if casa is not None else casa_della_casa()
    conosciute = list(dict.fromkeys([casa, *conosciute]))
    chiavi = fogli_con_chiavi(*case)
    percorso = os.environ.get("PATH", "") if percorso is None else percorso
    del_path = [(cartella, profonda) for cartella, profonda in _strumenti_del_path(
        percorso, case, CARTELLE_DI_SISTEMA_LINUX)
        if cartella.is_dir() and not any(cartella == c or c in cartella.parents for c in chiavi)]
    stanza = _Stanza()
    stanza.mosse += [*STANZA_LINUX, *_sistema_linux()]
    stanza.posti += [(Path(cartella), True) for cartella in CARTELLE_DI_SISTEMA_LINUX if os.path.isdir(cartella)]
    _personale_e_strumenti(stanza, case, sorted(cartella for cartella, _ in del_path))
    _codice_della_casa(stanza, casa, conosciute[1:])
    # Le cartelle provvisorie in comune: chiuse (K43), anche se la casa o uno strumento stanno lì.
    for comune in PROVVISORIE_COMUNI_LINUX:
        stanza.nascondi(_vero(comune))
    # La memoria dei controlli (mypy) si legge soltanto.
    cache = _vero(cache_controlli.cartella_cache("mypy").parent)
    if cache.is_dir():
        stanza.apri(cache)
    # Si scrive solo nel lavoro e nella provvisoria di questo comando.
    stanza.apri(lavoro, scrivibile=True)
    stanza.apri(_vero(provvisoria), scrivibile=True)
    # La scorta dei pacchetti scaricati dalla casa: si legge e basta (K40).
    if scorta is not None and _vero(scorta).exists():
        stanza.apri(_vero(scorta))
    _git_del_lavoro(stanza, lavoro)
    # Le chiavi dell'utente, poi i nomi delle chiavi: mai, nemmeno dentro le cartelle aperte.
    for chiave in chiavi:
        stanza.nascondi(chiave)
    stanza.chiudi_i_nomi(_regola_dei_nomi(conosciute, del_path, lavoro))
    _niente_chiavi_per_git(stanza, conosciute, lavoro)
    # Per ultimi, quando si sa che cosa si vede: i nomi corti (collegamenti) che portano agli strumenti aperti.
    for nome in (*(voce for voce in percorso.split(os.pathsep) if voce.startswith(os.sep)), sys.executable):
        stanza.collega(nome)
    return stanza.fine()


def _cartella_vuota(cartella: Path) -> bool:
    """Vero per una cartella vera (non un collegamento) senza niente dentro; falso anche se non si può guardare."""
    try:
        return cartella.is_dir() and not cartella.is_symlink() and not any(cartella.iterdir())
    except OSError:
        return False


@contextmanager
def _solo_nel_lavoro(worktree: Path | str, piattaforma: str) -> Iterator[None]:
    """Su Linux, finché un comando gira nel recinto, nel suo lavoro non ne parte un altro: il secondo aspetta.

    I file con un nome da chiave si chiudono con un tappo messo alla partenza, guardando che cosa c'è nel
    lavoro in quel momento. Se intanto un altro comando sposta le cartelle, il tappo finisce nel posto
    sbagliato e la chiave resta scoperta. Per questo ogni comando tiene per sé un lucchetto sulla cartella
    del lavoro, dalla ricerca fino a quando i suoi programmi sono spenti. Chi aspetta più di
    ATTESA_DEL_LAVORO_SECONDI viene rifiutato (sul Mac non serve: lì la regola guarda il nome quando il file si apre).

    Qui si toglie anche il segnaposto di git: se il lavoro non ha la sua macchina di git, la stanza ci mette
    una cartella `.git` vuota e ferma (vedi `_git_del_lavoro`), che resta sul disco."""
    lavoro = _vero(worktree)
    if sistema.nome(piattaforma) != "linux" or not lavoro.is_dir():
        yield
        return
    try:
        lucchetto = os.open(lavoro, os.O_RDONLY | os.O_DIRECTORY)
    except OSError as errore:
        raise LavoroNonAmmesso(f"recinto rifiutato: la cartella del lavoro ({lavoro}) non si può aprire "
                               f"({errore.strerror}); il codice dei modelli non si fa girare") from errore
    try:
        _aspetta_il_lavoro(lucchetto, lavoro)
        git = lavoro / ".git"
        segnaposto = not os.path.lexists(git) or _cartella_vuota(git)
        try:
            yield
        finally:
            if segnaposto:
                try:
                    os.rmdir(git)
                except OSError:
                    pass  # il segnaposto non c'è (il recinto non è partito): va bene così
    finally:
        os.close(lucchetto)  # chiuso il foglio, il lucchetto si apre


def _aspetta_il_lavoro(lucchetto: int, lavoro: Path) -> None:
    """Prende il lucchetto del lavoro, aspettando se un altro comando lo tiene; oltre il tempo massimo rifiuta.
    Se l'attesa dura più di qualche secondo lo scrive, una volta, sull'uscita degli errori."""
    inizio = time.monotonic()
    fine, da_dire = inizio + ATTESA_DEL_LAVORO_SECONDI, True
    while True:
        try:
            fcntl.flock(lucchetto, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= fine:
                raise LavoroNonAmmesso(f"recinto rifiutato: nel lavoro ({lavoro}) gira ancora un altro comando; "
                                       "nel recinto di Linux ne gira uno alla volta") from None
            if da_dire and time.monotonic() >= inizio + SILENZIO_DELL_ATTESA_SECONDI:
                da_dire = False
                print(f"recinto: in {lavoro} gira già un altro comando. Aspetto che finisca, al massimo "
                      f"{ATTESA_DEL_LAVORO_SECONDI // 60} minuti in tutto.", file=sys.stderr, flush=True)
            time.sleep(PASSO_DELL_ATTESA_SECONDI)


USO = "Uso: python -m tools.recinto --lavoro <cartella di lavoro> -- <comando> [argomenti...]"


def main(argv: list[str] | None = None) -> int:
    """K46: fa girare un comando nel recinto, con la cartella di lavoro data (le prove di session_sync.sh «land»).

    Il comando riceve solo l'ambiente pulito (tools/ambiente_pulito.py) con la casa finta come HOME, e risponde
    con l'uscita del comando. Se il recinto manca o la cartella non va bene: «non eseguito» e uscita 1."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" not in argv:
        print(USO, file=sys.stderr)
        return 2
    taglio = argv.index("--")
    opzioni, cmd = argv[:taglio], argv[taglio + 1:]
    lettore = argparse.ArgumentParser(prog="python -m tools.recinto", usage=USO)
    lettore.add_argument("--lavoro", required=True)
    lavoro = lettore.parse_args(opzioni).lavoro
    if not cmd:
        print(USO, file=sys.stderr)
        return 2
    try:
        with chiuso(cmd, lavoro) as dentro:
            return subprocess.run(dentro.argv, cwd=_vero(lavoro), check=False,
                                  env=ambiente_pulito.ambiente(dentro.casa_finta)).returncode
    except RecintoMancante as errore:
        print(f"non eseguito: {errore}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
