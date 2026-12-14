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
    # i semafori di Python: multiprocessing, prove in parallelo
    "(allow ipc-posix-sem)",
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
# I soli file di /dev che servono: buttare l'uscita (/dev/null), numeri a caso, e i canali già aperti
# del comando (/dev/fd: la sua entrata e la sua uscita). Non il terminale (/dev/tty) né i dischi.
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
           scorta: Path | str | None = None, percorso: str | None = None) -> Iterator[Chiuso]:
    """Il comando nel recinto con una cartella provvisoria nuova, solo sua, buttata all'uscita.

    Il comando la riceve come TMPDIR, TMP e TEMP; la casa finta (HOME) sta lì dentro. Se il
    recinto manca alza RecintoMancante e non resta niente sul disco. `percorso` è il PATH che
    avrà il comando, se è diverso da quello di chi chiama (vedi `comando`)."""
    base = cartella_provvisorie()
    base.mkdir(parents=True, exist_ok=True)
    provvisoria = _vero(tempfile.mkdtemp(prefix="recinto-", dir=base))
    try:
        casa_finta = provvisoria / "casa"
        casa_finta.mkdir()
        argv = comando(cmd, worktree, piattaforma=piattaforma, provvisoria=provvisoria, scorta=scorta,
                       percorso=percorso)
        yield Chiuso(argv, provvisoria, casa_finta)
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)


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
    if sistema.nome(piattaforma) == "mac":
        if not _ha_sandbox_exec():
            raise RecintoMancante(f"recinto mancante: {PROGRAMMA_MAC} non c'è, il codice dei modelli non si fa girare")
        profilo = _profilo_mac(Path(worktree), provvisoria, scorta=scorta, percorso=percorso)
        return [PROGRAMMA_MAC, "-p", profilo, *argv]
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


def fogli_con_chiavi(*case: Path) -> list[Path]:
    """I posti con le chiavi nelle cartelle personali date: l'elenco unico, per ogni recinto (Mac e Linux, O05)."""
    return [c / nome for c in case for nome in (*CARTELLE_CHIAVI, *ALTRE_CHIAVI)]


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
    cartelle di sistema (/usr/bin, /bin) non si ripetono."""
    candidate = [(_vero(voce), True) for voce in percorso.split(os.pathsep) if voce.startswith(os.sep)]
    candidate += [(_vero(python), False) for python in (sys.prefix, sys.base_prefix)]
    sistema = [Path(c) for c in CARTELLE_DI_SISTEMA]
    trovate = []
    for cartella, del_path in candidate:
        if any(cartella == c or cartella in c.parents for c in case):
            continue
        if any(cartella == s or s in cartella.parents for s in sistema):
            continue
        casa_utente = next((c for c in case if c in cartella.parents), None)
        parti = cartella.relative_to(casa_utente or cartella.anchor).parts
        if casa_utente is not None and parti[0] in MAI_RIAPERTE:
            continue
        if del_path and cartella.name in CARTELLE_DEI_PROGRAMMI and len(parti) > 2:
            cartella = cartella.parent
        trovate.append(cartella)
    return list(dict.fromkeys(trovate))


def _profilo_mac(worktree: Path, provvisoria: Path | str, casa_utente: Path | None = None,
                 casa: Path | None = None, scorta: Path | str | None = None,
                 percorso: str | None = None) -> str:
    """Le regole del recinto del Mac. Si parte da «tutto vietato» e si aprono solo le porte che
    servono (K41). Nel profilo vince l'ultima regola che combacia: per questo la cartella
    personale si chiude prima di riaprire quello che serve, e i divieti sulle parti private,
    sulle chiavi e sui `.env` stanno dopo tutti i permessi. I divieti scritti per nome restano,
    come seconda difesa: se un giorno una porta venisse aperta per sbaglio, loro la richiudono."""
    lavoro = _vero(worktree)
    case = [_vero(casa_utente)] if casa_utente is not None else _case_utente()
    casa = _vero(casa) if casa is not None else casa_della_casa()
    temp = _vero(provvisoria)
    cache = _vero(cache_controlli.cartella_cache("mypy").parent)
    strumenti = _cartelle_strumenti(os.environ.get("PATH", "") if percorso is None else percorso, case)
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
        f"(deny file-read* {_sottocartelle(DATI_DEI_SERVIZI)})",
        # Le parti private della casa.
        f"(deny file-read* {_sottocartelle(casa / nome for nome in CASA_PRIVATA)})",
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
        # Le chiavi dell'utente e i file che finiscono in .env: mai, nemmeno dentro le cartelle permesse.
        f"(deny file-read* {_sottocartelle(fogli_con_chiavi(*case))})",
        f"(deny file-read* {NOMI_CON_CHIAVI})",
    ]
    return "\n".join(righe) + "\n"
