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
G92: il dubbio cade solo con una prova che quel processo non può essere un pezzo del comando (vedi `_scegli`);
senza prova il dubbio resta. Chi raccoglie gli orfani non si indovina: si chiede al sistema con un orfano di
prova (`_raccoglitore`). Accanto a ogni numero si scrive il nome del programma, mai i suoi argomenti.
G92c: nomi, comandi e ambienti li scrivono gli altri programmi, e possono avere pezzi che non sono lettere intere:
si leggono sempre con `errors="replace"`. Se l'elenco si rompe lo stesso, per qualunque motivo, il limite va avanti:
il comando parte, allo scadere si ferma, e quello che non si è potuto controllare si scrive.
"""

from __future__ import annotations

import ctypes
import functools
import os
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Iterable
from pathlib import Path

CODICE_SCADUTO = 124
CODICE_RESTA_ACCESO = 125  # tempo scaduto e un processo non si è lasciato fermare: rosso
NOME_SEGNO = "ASH_LIMITE_TEMPO_SEGNO"
SECONDI_DI_GARBO = 1.0  # dopo SIGTERM, quanto si aspetta prima di SIGKILL
INTERVALLO_ELENCO = 2.0  # ogni quanti secondi, mentre il comando lavora, si aggiorna l'elenco dei suoi discendenti
PROC = Path("/proc")
LETTURE_DI_PROC = 3  # la prima legge tutti, le altre solo chi è nato intanto
GIRI_DI_CONTROLLO = 10  # quante volte si rifà l'elenco prima di dire che non c'è nessun dubbio
GIRI_CON_FINITI = 3  # in quanti di questi giri qualcuno finisce mentre lo si guarda, prima che sia un dubbio
PAUSA_FRA_I_GIRI = 0.05
SECONDI_DI_MEMORIA = 5  # per quanto vale la risposta su chi raccoglie gli orfani: basta per tutti i giri
ELENCO_VECCHIO = 0.005  # dopo questi secondi l'elenco dei processi si rifà
IDENTITA_DEL_PROCESSO = 17  # PROC_PIDUNIQIDENTIFIERINFO, in bsd/sys/proc_info_private.h di macOS
# Accende un figlio che accende un nipote e muore subito: il nipote scrive il numero di chi lo ha adottato.
ORFANO_DI_PROVA = """import os, time
padre = os.getpid()
if os.fork() == 0:
    while os.getppid() == padre:
        time.sleep(0.01)
    print(os.getppid(), flush=True)
os._exit(0)
"""


class _Elenco(dict):
    """numero → (padre, comando e ambiente). In `gruppi` c'è il gruppo di ogni processo, letto nello stesso momento:
    così si sa di chi è un programma anche se finisce subito dopo. In `nascite`, solo su Linux, quando è nato."""

    def __init__(self) -> None:
        super().__init__()
        self.gruppi: dict[int, int] = {}
        self.nascite: dict[int, str] = {}


def _elenco_ps() -> dict[int, tuple[int, str]]:
    """numero → (padre, comando e ambiente) dei processi dell'utente, da `ps -E` (Mac e BSD)."""
    argv = ["ps", "-E", "-x", "-ww", "-o", "pid=,ppid=,pgid=,command="]
    uscita = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=30, check=True,
                            env={**os.environ, "LC_ALL": "C"}).stdout
    processi = _Elenco()
    for riga in uscita.splitlines():
        parti = riga.split(None, 2)
        if len(parti) < 2 or not parti[0].isdigit() or not parti[1].isdigit():
            continue
        numero, testo = int(parti[0]), parti[2] if len(parti) == 3 else ""
        gruppo, _, comando = testo.partition(" ")
        if gruppo.isdigit():  # se il gruppo manca, resta solo una prova in meno
            processi.gruppi[numero], testo = int(gruppo), comando
        processi[numero] = (int(parti[1]), testo)
    return processi


def _leggi_proc(cartella: Path) -> tuple[int, int, str] | None:
    """(padre, gruppo, comando e ambiente) di un processo in /proc; None se è finito o è di un altro utente."""
    try:
        stato = (cartella / "stat").read_text(errors="replace")  # Linux taglia i nomi, anche a metà di una lettera
    except OSError:  # finito nel frattempo
        return None
    campi = stato.rsplit(")", 1)[-1].split()
    if len(campi) < 3 or not campi[1].isdigit() or not campi[2].isdigit() or _spento(campi):
        return None
    testo = _testo_proc(cartella, primo_filo_finito=campi[0] == "Z")
    return None if testo is None else (int(campi[1]), int(campi[2]), testo)


def _testo_proc(cartella: Path, primo_filo_finito: bool) -> str | None:
    """Comando e ambiente di un processo in /proc; None se è finito o è di un altro utente.

    - Se è finito solo il primo filo, il sistema non dice più niente di lui: si legge da un altro filo.
    - Se il processo è dell'utente ma il sistema vieta di leggerlo, il testo è vuoto: resta nell'elenco e può essere
      un dubbio, ma non si riconosce e quindi non si ferma (vedi `_stesso`)."""
    fili = [cartella]
    if primo_filo_finito:
        try:
            fili = [filo for filo in (cartella / "task").iterdir() if filo.name != cartella.name]
        except OSError:  # finito nel frattempo
            return None
    for filo in fili:
        try:
            ambiente = (filo / "environ").read_bytes()  # per primo: se è vietato si sa subito
            comando = (filo / "cmdline").read_bytes()
        except PermissionError:
            return "" if _dell_utente(cartella) else None
        except OSError:  # finito nel frattempo: forse ce n'è un altro
            continue
        return (comando + b"\0" + ambiente).decode("utf-8", "replace").replace("\0", " ")
    return None


def _dell_utente(cartella: Path) -> bool:
    """Vero se il processo in /proc è di chi lancia questo programma (il primo numero della riga «Uid:»)."""
    try:
        righe = (cartella / "status").read_text(errors="replace").splitlines()
    except OSError:
        return False
    return any(riga.split()[:2] == ["Uid:", str(os.getuid())] for riga in righe)


def _nascita(cartella: Path) -> str:
    """Quando è nato un processo in /proc (22° campo di stat), vuoto se non si sa. Non cambia se cambia programma."""
    try:
        stato = (cartella / "stat").read_text(errors="replace")
    except OSError:
        return ""
    return "".join(stato.rsplit(")", 1)[-1].split()[19:20])


def _elenco_proc(radice: Path = PROC) -> dict[int, tuple[int, str]]:
    """numero → (padre, comando e ambiente) dei processi dell'utente in /proc.

    Leggerli tutti richiede tempo: alla fine si leggono anche quelli nati nel frattempo, che sono pochi."""
    processi = _Elenco()
    letti: set[str] = set()
    for _ in range(LETTURE_DI_PROC):
        nati = {c.name for c in radice.iterdir() if c.name.isdigit()} - letti
        letti |= nati
        for nome in sorted(nati, key=int):
            letto = _leggi_proc(radice / nome)
            if letto:
                padre, processi.gruppi[int(nome)], testo = letto
                processi[int(nome)] = (padre, testo)
                processi.nascite[int(nome)] = _nascita(radice / nome)
    return processi


def _spento(campi: list[str]) -> bool:
    """Un processo già finito che nessuno ha ancora raccolto. `campi` è /proc/<numero>/stat dopo il nome.

    Se ha ancora altri fili accesi (18° campo) il programma lavora lo stesso, anche se il primo filo è finito."""
    fili = campi[17] if len(campi) > 17 else "1"
    return campi[0] == "Z" and fili in ("0", "1")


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
            if figlio in processi and (testo or figlio not in noti):  # vuoto: adesso è vietato leggerlo
                noti[figlio] = testo


def _aggiorna(radice: int, noti: dict[int, str]) -> bool:
    """Aggiorna l'elenco dei discendenti; False se l'elenco dei processi non si legge (es. `ps` vietato)."""
    try:
        _aggiungi_discendenti(radice, _processi(), noti)
    except Exception:  # qualunque errore: senza elenco si va avanti, senza limite di tempo no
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


@functools.lru_cache(maxsize=1)
def _orfano_di_prova(_momento: int = 0) -> int:
    """Accende un orfano di prova e risponde con il numero di chi lo ha adottato."""
    uscita = subprocess.run([sys.executable, "-I", "-S", "-c", ORFANO_DI_PROVA],
                            capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    if not uscita.isdigit():
        raise OSError("non riesco a sapere chi raccoglie i processi rimasti senza padre")
    return int(uscita)


def _raccoglitore() -> int:
    """Chi adotta gli orfani di questo programma, e quindi anche quelli del comando: il processo 1 sul Mac; su
    Linux può essere un altro. Si chiede al sistema, perché l'elenco dei padri può avere un buco (un antenato di
    un altro utente o che non si lascia leggere) e nascondere proprio chi raccoglie.

    Accendere l'orfano di prova è lento: la risposta si tiene per pochi secondi. Limite, solo su Linux: se proprio
    in quei secondi chi raccoglie finisce, il suo successore si riconosce solo se è un antenato che si vede."""
    return _orfano_di_prova(int(time.monotonic() // SECONDI_DI_MEMORIA))


def _orfani_nuovi(prima: dict[int, tuple[int, str]] | None) -> list[int]:
    """Processi dell'utente nati durante il lavoro e rimasti senza padre: adottati dal processo 1, da un
    antenato di questo programma o da chi raccoglie gli orfani (`_raccoglitore`). Chi sta in un gruppo di prima
    (`_gruppi_di_prima`) è di altri e non si conta. Senza l'elenco di prima
    non si può dire chi è nuovo: OSError.

    Non si scarta chi è già nell'elenco dei discendenti visti: se avesse ancora lo stesso testo l'avrebbe
    fermato `_ferma_rimasti`; se è ancora acceso con un testo diverso (si è tolto il segno dopo essere stato
    visto) è proprio un pezzo del comando che non si è riusciti a fermare."""
    if prima is None:
        raise OSError("manca l'elenco dei processi preso prima di lanciare il comando")
    io = os.getpid()
    adesso = _processi()
    if not _nati_dopo(prima, adesso) - {io}:
        return []
    inizio = time.monotonic()
    raccoglitore = _raccoglitore()
    if time.monotonic() - inizio > ELENCO_VECCHIO:  # chi è nell'elenco va guardato subito, prima che finisca
        adesso = _processi()
    nuovi = {n: adesso[n][0] for n in _nati_dopo(prima, adesso) if n != io}
    adottivi = {1, raccoglitore} | _antenati(io, adesso)
    di_prima, gruppi = _gruppi_di_prima(prima, adesso), getattr(adesso, "gruppi", {})
    return sorted(n for n, padre in nuovi.items() if padre in adottivi and gruppi.get(n) not in di_prima)


def _nati_dopo(prima: dict[int, tuple[int, str]], adesso: dict[int, tuple[int, str]]) -> set[int]:
    """Chi non c'era prima: ha un numero nuovo, oppure ha preso il numero di un processo di prima ormai finito.

    Il secondo caso si riconosce da quando è nato, e solo su Linux. Limite sul Mac: lì i numeri vanno in fila fino a
    99.999, quindi un numero può tornare solo se durante il lavoro si accendono circa centomila programmi."""
    vecchie, nuove = getattr(prima, "nascite", {}), getattr(adesso, "nascite", {})
    return {n for n in adesso
            if n not in prima or (vecchie.get(n) and nuove.get(n) and vecchie[n] != nuove[n])}


def _ancora_accesi(prima: dict[int, tuple[int, str]], adesso: dict[int, tuple[int, str]]) -> list[int]:
    """I processi accesi già prima del comando che ci sono ancora: stesso numero, stessa nascita e stesso testo."""
    nati_dopo = _nati_dopo(prima, adesso)
    return [n for n, (_, testo) in prima.items()
            if n in adesso and n not in nati_dopo and _stesso(adesso[n][1], testo)]


def _gruppi_di_prima(prima: dict[int, tuple[int, str]], adesso: dict[int, tuple[int, str]]) -> set[int]:
    """I gruppi in cui c'è ancora un processo acceso già prima del comando.

    Un pezzo del comando non può entrarci: sta in una sessione nuova, e il sistema vieta di passare al gruppo di
    un'altra sessione. Il gruppo si legge insieme all'elenco: la prova vale anche per chi finisce subito dopo."""
    gruppi = getattr(adesso, "gruppi", {})
    return {gruppi[n] for n in _ancora_accesi(prima, adesso) if n in gruppi}


def _sessioni(numeri: Iterable[int]) -> set[int]:
    """Le sessioni dei processi indicati; chi non si legge si salta."""
    trovate = set()
    for numero in numeri:
        try:
            trovate.add(os.getsid(numero))
        except OSError:  # finito nel frattempo, o vietato
            continue
    return trovate


class _Identita(ctypes.Structure):
    """struct proc_uniqidentifierinfo di macOS (56 byte)."""

    _fields_ = [("programma", ctypes.c_uint8 * 16), ("unico", ctypes.c_uint64), ("unico_padre", ctypes.c_uint64),
                ("versione", ctypes.c_int32), ("versione_primo_padre", ctypes.c_int32),
                ("riserva", ctypes.c_uint64 * 2)]


def _identita(numero: int) -> _Identita | None:
    """L'identità di un processo secondo macOS; None dove non si può sapere (e sempre su Linux)."""
    chiedi = getattr(ctypes.CDLL(None), "proc_pidinfo", None)
    if chiedi is None:
        return None
    chiedi.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
    dati = _Identita()
    letti = chiedi(numero, IDENTITA_DEL_PROCESSO, 0, ctypes.byref(dati), ctypes.sizeof(dati))
    return dati if letti == ctypes.sizeof(dati) else None


def _servizio(numero: int) -> str:
    """Su Linux il servizio di systemd (`….service`) in cui gira il processo; vuoto se non c'è o non si sa."""
    try:
        righe = (PROC / str(numero) / "cgroup").read_text(errors="replace").splitlines()
    except OSError:
        return ""
    for riga in righe:
        numero_albero, _, resto = riga.partition(":")
        nome_albero, _, percorso = resto.partition(":")
        if percorso.endswith(".service") and (numero_albero == "0" or nome_albero == "name=systemd"):
            return percorso
    return ""


def _acceso_dal_sistema(numero: int) -> bool:
    """Vero solo se c'è la prova che il processo l'ha acceso il gestore dei servizi del sistema.

    - Mac: il primo padre, che resta scritto anche dopo l'adozione e dopo un cambio di programma, è il processo 1
      (launchd). Un orfano adottato da launchd ha come primo padre chi lo ha acceso davvero.
    - Linux: gira in un servizio di systemd diverso dal nostro. Un figlio nasce sempre nel gruppo di chi lo accende.

    Limite: se un pezzo del comando chiede al gestore (launchd o systemd) di accendere un programma, quel
    programma risulta acceso dal gestore e non diventa un dubbio."""
    suo, primo = _identita(numero), _identita(1)
    if suo and primo:
        return 0 < primo.versione == suo.versione_primo_padre
    return _servizio(numero) not in ("", _servizio(os.getpid()))


def _sessioni_di_prima(prima: dict[int, tuple[int, str]], adesso: dict[int, tuple[int, str]]) -> set[int]:
    """Le sessioni in cui c'è ancora un processo acceso già prima del comando.

    Non basta che il numero della sessione esistesse prima: se quella è finita, il numero è tornato libero e può
    averlo preso una sessione aperta dal comando. Finché dentro c'è un processo di prima, invece, è di altri."""
    return _sessioni(_ancora_accesi(prima, adesso))


def _nome(numero: int) -> str:
    """Il nome del programma, senza cartella e senza argomenti: negli argomenti può esserci una chiave."""
    try:
        file_nome = PROC / str(numero) / "comm"
        nome = file_nome.read_text() if PROC.is_dir() else subprocess.run(
            ["ps", "-o", "comm=", "-p", str(numero)], capture_output=True, text=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError, ValueError):  # già finito, `ps` vietato, nome non leggibile
        nome = ""
    return "".join(c for c in nome.strip().rpartition("/")[2] if c.isprintable()) or "nome sconosciuto"


def _nomi(nomi: dict[int, str]) -> str:
    """Numeri e nomi per l'avviso: «12, 34 (12 = sleep, 34 = python3)»."""
    return (f"{', '.join(str(n) for n in nomi)} "
            f"({', '.join(f'{n} = {nome}' for n, nome in nomi.items())})")


def _guarda_subito(candidati: list[int], di_altri: set[int]) -> dict[int, int | None]:
    """La sessione di ogni candidato, None se è già finito. Chi è acceso dal sistema va in `di_altri`."""
    sessioni: dict[int, int | None] = {}
    for numero in candidati:
        try:
            sessione = os.getsid(numero)
        except ProcessLookupError:
            sessione = None
        if sessione is not None and _acceso_dal_sistema(numero):
            di_altri.add(numero)
        else:
            sessioni[numero] = sessione
    return sessioni


def _scegli(candidati: list[int], prima: dict[int, tuple[int, str]],
            di_altri: set[int]) -> tuple[dict[int, str], dict[int, str]]:
    """Fra i candidati, quelli che restano un dubbio e quelli finiti prima di sapere di chi erano, con il nome.

    Un candidato si scarta solo se c'è la prova che non è rimasto dal comando. Le prove sono quattro, in quest'ordine.
    La prima si guarda in `_orfani_nuovi`, che quei programmi non li mette nemmeno fra i candidati; le altre tre si
    guardano qui, e il numero va in `di_altri`:
    - sta nel gruppo di un processo di prima (`_gruppi_di_prima`);
    - l'ha acceso il gestore dei servizi del sistema (con il limite scritto in `_acceso_dal_sistema`);
    - sta in una sessione con dentro un processo di prima. Il comando parte in una sessione nuova e da lì si può
      solo aprirne un'altra ancora più nuova, mai entrare in quella di altri;
    - non è stato adottato: il padre non è chi raccoglie gli orfani, quindi l'ha acceso lui (per esempio la casa
      che intanto lancia altro).
    Il gruppo si legge insieme all'elenco; gestore e sessione si chiedono subito, prima di ogni altra cosa. Così
    queste tre valgono anche se poi il programma finisce."""
    sessioni = _guarda_subito(candidati, di_altri)
    nomi = {numero: _nome(numero) for numero in sessioni}
    adesso, adottivi = _processi(), {1, _raccoglitore()}
    sessioni_di_prima = _sessioni_di_prima(prima, adesso)
    dubbi, finiti = {}, {}
    for numero, sessione in sessioni.items():
        if sessione in sessioni_di_prima:
            di_altri.add(numero)
        elif sessione is None or numero not in adesso:
            finiti[numero] = nomi[numero]
        elif adesso[numero][0] in adottivi:
            dubbi[numero] = nomi[numero]
        else:
            di_altri.add(numero)
    return dubbi, finiti


def _dubbi(prima: dict[int, tuple[int, str]] | None) -> dict[int, str]:
    """Gli orfani nuovi che potrebbero essere un pezzo del comando, con il nome: tutti, tranne quelli di altri.

    Un elenco solo non basta: un pezzo che si riaccende di continuo con un numero nuovo può nascere e finire
    fra una lettura e l'altra. Per questo si guarda più volte, ricordando chi è già risultato di altri. Chi
    finisce una volta può essere un programma qualunque; se succede in più giri è un pezzo che si riaccende, e
    resta un dubbio. Limite: sul Mac non è provato con un pezzo che si riaccende senza nessuna pausa."""
    finiti: dict[int, str] = {}
    di_altri: set[int] = set()
    giri_con_finiti = 0
    for _ in range(GIRI_DI_CONTROLLO):
        candidati = [n for n in _orfani_nuovi(prima) if n not in di_altri]
        dubbi, persi = _scegli(candidati, prima or {}, di_altri) if candidati else ({}, {})
        if dubbi:
            return dubbi
        finiti.update(persi)
        giri_con_finiti += bool(persi)
        if giri_con_finiti == GIRI_CON_FINITI:
            return finiti
        time.sleep(PAUSA_FRA_I_GIRI)
    return {}


def _finito(codice: int, radice: int, segno: str, noti: dict[int, str]) -> int:
    """K99: il comando è finito in tempo, ma un pezzo staccato può essere ancora acceso: si cerca e si ferma."""
    noti.pop(radice, None)  # il comando stesso è finito: il suo numero può tornare libero
    try:
        trovati = _rimasti(segno, noti)
        rimasti = _ferma_rimasti(segno, noti) if trovati else []
    except Exception as errore:
        print(f"Non riesco a cercare i pezzi staccati rimasti accesi: {errore}", file=sys.stderr)
        return codice
    if rimasti:
        print(f"resta acceso un processo: {_nomi({n: _nome(n) for n in rimasti})}", file=sys.stderr)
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
        dubbi = {} if rimasti else _dubbi(prima)
    except Exception as errore:
        print(f"Fermato dopo {secondi} secondi, ma non riesco a controllare se resta acceso un processo: "
              f"{errore}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    if rimasti:
        print(f"resta acceso un processo: {_nomi({n: _nome(n) for n in rimasti})}", file=sys.stderr)
        return CODICE_RESTA_ACCESO
    if dubbi:
        print(f"Fermato dopo {secondi} secondi, ma non riesco a controllare se resta acceso un processo: "
              f"nati durante il lavoro e senza padre {_nomi(dubbi)}", file=sys.stderr)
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
    except Exception:  # il comando parte lo stesso; allo scadere `_orfani_nuovi` dice che l'elenco manca
        prima = None
    p = subprocess.Popen(argv, env=ambiente, start_new_session=True)
    noti: dict[int, str] = {}
    try:
        codice = _aspetta(p, secondi, noti)
    except subprocess.TimeoutExpired:
        return _scaduto(p, secondi, segno, noti, prima)
    return _finito(codice, p.pid, segno, noti)
