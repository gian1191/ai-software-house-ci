"""Il recinto: il codice scritto dai modelli gira chiuso, prima che qualcuno lo abbia letto.

Dentro il recinto il codice:
- non può usare la rete (niente internet, niente servizi accesi sul computer);
- non può leggere le chiavi dell'utente (~/.ssh, ~/.config, ~/.aws, ~/.gnupg), i file `.env`
  e le parti private della casa (sessioni, impostazioni, banche dati: tutto quello che non è
  già nel progetto su GitHub);
- può scrivere solo nella cartella del lavoro e in una cartella provvisoria solo sua (K43);
- non vede le cartelle provvisorie in comune con il resto del computer ($TMPDIR, /tmp): lì
  programmi che girano fuori (npm, node) raccolgono memorie e le eseguono senza chiedersi chi le ha scritte.

`chiuso(cmd, worktree)` è il modo di usarlo: un gestore di contesto che crea la cartella provvisoria
del comando, dà il comando avvolto nel recinto, pronto per `subprocess.run`, e alla fine butta la
cartella. La regola «una provvisoria nuova per comando» non dipende dal Mac: il recinto per Linux
(ordine O05) la riusa così com'è. Sul Mac il recinto è il programma PROGRAMMA_MAC (già nel sistema, gratuito). Dove il
recinto non c'è, `comando` alza `RecintoMancante`: la casa si ferma, non prosegue senza.
Il profilo del Mac sta in `_profilo_mac`; il recinto per Linux (ordine O05) si aggiunge accanto,
senza cambiare chi usa `comando`.
"""
from __future__ import annotations

import os
import pwd
import shutil
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from tools import cache_controlli, sistema

PROGRAMMA_MAC = "/usr/bin/sandbox-exec"  # solo-mac: ok (scelto con sistema.nome; Linux = ordine O05)

# Cartelle dell'utente con le chiavi: mai leggibili dal codice dei modelli.
CARTELLE_CHIAVI = (".ssh", ".config", ".aws", ".gnupg")

# Parti private della casa (quelle che .gitignore tiene fuori da GitHub): sessioni, impostazioni,
# banche dati, materiale locale. Il codice della casa invece resta leggibile: è già su GitHub e
# serve per far girare i controlli (land_checks) e il Python della casa (.venv).
CASA_PRIVATA = ("runs", "work", "databases", "analisi", "skills-sorgenti", "regole", ".claude",
                "house-config.json")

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


class RecintoMancante(RuntimeError):
    """Il recinto non c'è su questo computer: il codice dei modelli non si fa girare."""


class LavoroNonAmmesso(RecintoMancante):
    """La cartella del lavoro aprirebbe il recinto (la casa, la cartella personale, la radice...)."""


def casa_della_casa() -> Path:
    """La cartella della casa (la stessa di orchestrator.HOUSE_DIR)."""
    return Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent.parent)).resolve()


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
           scorta: Path | str | None = None) -> Iterator[Chiuso]:
    """Il comando nel recinto con una cartella provvisoria nuova, solo sua, buttata all'uscita.

    Il comando la riceve come TMPDIR, TMP e TEMP; la casa finta (HOME) sta lì dentro. Se il
    recinto manca alza RecintoMancante e non resta niente sul disco."""
    base = cartella_provvisorie()
    base.mkdir(parents=True, exist_ok=True)
    provvisoria = _vero(tempfile.mkdtemp(prefix="recinto-", dir=base))
    try:
        casa_finta = provvisoria / "casa"
        casa_finta.mkdir()
        argv = comando(cmd, worktree, piattaforma=piattaforma, provvisoria=provvisoria, scorta=scorta)
        yield Chiuso(argv, provvisoria, casa_finta)
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)


def comando(cmd: str | list[str], worktree: Path | str, piattaforma: str = sys.platform, *,
            provvisoria: Path | str, scorta: Path | str | None = None) -> list[str]:
    """Il comando avvolto nel recinto. Un testo gira con /bin/sh -c, una lista così com'è.

    `provvisoria` è la cartella provvisoria solo di questo comando (la crea e la butta `chiuso`):
    l'unica scrivibile oltre al lavoro, data al comando come TMPDIR, TMP e TEMP, così non
    dipende dall'ambiente di chi chiama (K43).
    Nessun comando ha la rete, nemmeno l'installazione dei pacchetti: i pacchetti li scarica la
    casa da fuori (tools/scarico_pacchetti.py) e `scorta` è la cartella dove li ha messi, che il
    recinto può solo leggere (K40).
    """
    argv = ["/bin/sh", "-c", cmd] if isinstance(cmd, str) else [str(parte) for parte in cmd]
    _controlla_lavoro(Path(worktree))
    if scorta is not None:
        _controlla_lavoro(Path(scorta))  # la scorta non può aprire la casa, la cartella personale o le chiavi
    provvisoria = _vero(provvisoria)
    argv = ["/usr/bin/env", *(f"{nome}={provvisoria}" for nome in ("TMPDIR", "TMP", "TEMP")), *argv]
    if sistema.nome(piattaforma) == "mac":
        if not _ha_sandbox_exec():
            raise RecintoMancante(f"recinto mancante: {PROGRAMMA_MAC} non c'è, il codice dei modelli non si fa girare")
        return [PROGRAMMA_MAC, "-p", _profilo_mac(Path(worktree), provvisoria, scorta=scorta), *argv]
    raise RecintoMancante(f"recinto mancante: su questo computer ({sistema.nome(piattaforma)}) il recinto non c'è "
                          "ancora (arriva con l'ordine O05), il codice dei modelli non si fa girare")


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


def _sopra(*percorsi: Path) -> list[Path]:
    """Le cartelle che contengono i percorsi dati, senza doppioni."""
    return list(dict.fromkeys(c for p in percorsi for c in p.parents))


def _sottocartelle(percorsi) -> str:
    return " ".join(f"(subpath {_stringa(p)})" for p in percorsi)


def _profilo_mac(worktree: Path, provvisoria: Path | str, casa_utente: Path | None = None,
                 casa: Path | None = None, scorta: Path | str | None = None) -> str:
    """Le regole del recinto del Mac. Nel profilo vince l'ultima regola che combacia:
    per questo i divieti sulle chiavi stanno dopo i permessi di scrittura."""
    lavoro = _vero(worktree)
    case = [_vero(casa_utente)] if casa_utente is not None else _case_utente()
    casa = _vero(casa) if casa is not None else casa_della_casa()
    temp = _vero(provvisoria)
    cache = _vero(cache_controlli.cartella_cache("mypy").parent)
    righe = [
        "(version 1)",
        "(allow default)",
        # Niente rete: né internet né i servizi accesi sul computer.
        "(deny network*)",
        # Niente citofono verso i programmi del Mac che stanno fuori dal recinto.
        f"(deny mach-lookup {' '.join(f'(global-name {_stringa(nome)})' for nome in SERVIZI_CITOFONO)})",
        f"(deny process-exec {' '.join(f'(literal {_stringa(p)})' for p in PROGRAMMI_CITOFONO)})",
        # Niente lavori affidati al gestore dei servizi del Mac (anche da una copia del suo programma): girerebbero fuori.
        "(deny job-creation)",
        # Le parti private della casa.
        f"(deny file-read* {_sottocartelle(casa / nome for nome in CASA_PRIVATA)})",
        # Le cartelle provvisorie in comune con i programmi che girano fuori: chiuse (K43). Si vede solo
        # che una cartella c'è (i programmi risalgono il percorso), non cosa contiene.
        f"(deny file-read* {_sottocartelle(PROVVISORIE_COMUNI)})",
        f"(allow file-read-metadata {_sottocartelle(PROVVISORIE_COMUNI)})",
        # Le cartelle sopra il lavoro e sopra la provvisoria esistono e si attraversano (i programmi
        # risalgono il percorso, per esempio per sapere dove si trovano): si vede che ci sono, non cosa contengono.
        f"(allow file-read-metadata {' '.join(f'(literal {_stringa(p)})' for p in _sopra(lavoro, temp))})",
        # La memoria dei controlli (mypy) si legge soltanto: chi la usa ne fa una copia nella provvisoria.
        f"(allow file-read* {_sottocartelle((cache,))})",
        # Si scrive solo nel lavoro e nella provvisoria di questo comando.
        "(deny file-write*)",
        f"(allow file-read* file-write* {_sottocartelle((lavoro, temp))})",
        # La scorta dei pacchetti scaricati dalla casa (in runs/<sessione>): si legge e basta (K40).
        *([f"(allow file-read* {_sottocartelle((_vero(scorta),))})"] if scorta is not None else []),
        '(allow file-write* (subpath "/dev"))',
        # La macchina di git del lavoro resta della casa: niente ganci piantati da dentro.
        f"(deny file-write* (subpath {_stringa(lavoro / '.git')}))",
        # Le chiavi dell'utente e i file .env: mai, nemmeno dentro le cartelle permesse.
        f"(deny file-read* {_sottocartelle(c / nome for c in case for nome in CARTELLE_CHIAVI)})",
        '(deny file-read* (regex #"/\\.env(\\.[^/]*)?$"))',
    ]
    return "\n".join(righe) + "\n"
