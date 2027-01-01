"""Unico punto da cui partono le notifiche del Mac: durante le prove non ne esce nessuna vera.

Le prove del freno mandavano sul Mac di Titolare lo stesso avviso del freno vero (5/12). Due barriere: durante le
prove `osascript` nel PATH è quello finto di tools/senza_notifiche (lo ereditano script shell e sottoprocessi), e
`manda` non usa mai il vero subprocess. Un finto `esegui` passa sempre; lo impone tests/test_regola_notifica_mac.py.
C95: con il vero subprocess.run la notifica ha un tempo massimo (TEMPO_NOTIFICA, come Telegram): se il programma non
torna si va avanti e lo si scrive nel registro (stderr), così chi chiama non resta fermo per minuti.
G51: dove il programma delle notifiche del Mac non c'è (Oracle, cloud) l'avviso va lo stesso a Telegram.
G51b: lì, se manca lo script di Telegram del Mac, lo manda tools/telegram_notifica.py (chiave solo nell'ambiente); e
`manda` risponde la verità: vero solo se l'avviso è partito da almeno una delle due strade.
S32: le prove si riconoscono in qualunque modo siano lanciate, e lo sanno anche i programmi che fanno partire.
O03: chi ha solo un titolo e un testo chiama `manda_ovunque`, che sceglie la strada giusta per questo computer.
"""
from __future__ import annotations

import os
import subprocess
import sys
from importlib.machinery import PathFinder
from pathlib import Path

_VERI = (subprocess.run, subprocess.Popen)
FINTI = Path(__file__).resolve().parent / "senza_notifiche"


CHIAVE_PROVE = "CASA_SOTTO_PROVA"  # nell'ambiente: la ereditano i programmi lanciati da una prova


def _foglio_di_prove(percorso: object) -> bool:
    """Vero se il file sta nella cartella `tests` di questo progetto o di una sua copia (un progetto diverso non conta)."""
    return isinstance(percorso, str) and "tests" in percorso and any(
        cartella.name == "tests" and (cartella.parent / "tools" / "notifica_mac.py").is_file()
        for cartella in Path(percorso).parents)


def sotto_prova(moduli=sys.modules, ambiente=os.environ) -> bool:
    """Vero dentro le prove, comunque siano partite: `python -m unittest`, un foglio di prove del progetto caricato da
    chiunque (pytest, un programmino), o un processo lanciato da una prova (ha CHIAVE_PROVE nell'ambiente).

    Non basta vedere `unittest` fra i moduli: lo caricano anche le librerie della casa che lavora."""
    spec = getattr(moduli.get("__main__"), "__spec__", None)
    return bool(ambiente.get(CHIAVE_PROVE)) or getattr(spec, "name", "").partition(".")[0] == "unittest" or any(
        _foglio_di_prove(getattr(modulo, "__dict__", {}).get("__file__")) for modulo in list(moduli.values()))


def zittisci(ambiente=os.environ) -> None:
    """Mette l'osascript finto davanti nel PATH e la chiave delle prove: valgono anche per tutto ciò che parte da qui."""
    parti = ambiente.get("PATH", os.defpath).split(os.pathsep)
    ambiente["PATH"] = os.pathsep.join([str(FINTI), *(p for p in parti if p != str(FINTI))])
    ambiente[CHIAVE_PROVE] = "1"


class Vedetta:
    """In `sys.meta_path` zittisce appena si carica un foglio di prove, anche se gli strumenti erano già caricati.
    Non trova mai niente lei: risponde None e Python cerca come sempre."""

    @staticmethod
    def find_spec(nome, percorsi=None, _modulo=None) -> None:
        if nome.rpartition(".")[2].startswith("test"):
            trovato = PathFinder.find_spec(nome, percorsi)
            if trovato and _foglio_di_prove(trovato.origin):
                zittisci()


sys.meta_path.insert(0, Vedetta)
_NOTIFICA = "display notification "
_CON_TITOLO = ' with title "'
TELEGRAM = Path.home() / ".house-notify" / "telegram_notifica.py"
CHIAVI_TELEGRAM = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")  # come tools/telegram_notifica.CHIAVI
RADICE = Path(__file__).resolve().parent.parent
TEMPO_NOTIFICA = 10  # secondi


def titolo_e_testo(comando: list[str]) -> tuple[str, str] | None:
    """(titolo, testo) di un comando osascript di notifica, nella forma con argomenti o con lo script dentro."""
    if "on run argv" in comando and len(comando) >= 2:
        return comando[-1], comando[-2]
    return _da_script(" ".join(comando[2:3]))


def _da_script(script: str) -> tuple[str, str] | None:
    """(titolo, testo) dallo script «display notification TESTO with title "TITOLO"», letto senza espressioni regolari."""
    inizio = script.find(_NOTIFICA)
    if inizio < 0:
        return None
    testo, trovato, dopo = script[inizio + len(_NOTIFICA):].partition(_CON_TITOLO)
    titolo, chiuso, _ = dopo.partition('"')
    if not trovato or not chiuso or not testo or testo[0].isspace():
        return None
    if len(testo) >= 2 and testo[0] == testo[-1] == '"':
        testo = testo[1:-1]
    return titolo, testo


def _programma_telegram() -> list[str] | None:
    """Chi manda su Telegram: lo script del Mac (che filtra e raggruppa) o, dove non c'è, quello del progetto se nell'ambiente
    ci sono le chiavi. None se qui non c'è né l'uno né l'altro."""
    if TELEGRAM.exists():
        return [str(TELEGRAM)]
    if all(os.environ.get(nome) for nome in CHIAVI_TELEGRAM):
        return [sys.executable, "-m", "tools.telegram_notifica"]
    return None


def verso_telegram(comando: list[str], esegui=subprocess.run) -> bool | None:
    """Gira la stessa notifica a Telegram: vero se è partita, falso se no, None se qui Telegram non c'è (o non è una
    notifica, o siamo dentro le prove). Mai un errore verso chi chiama."""
    from tools import notifica_cliccabile

    voce = notifica_cliccabile.voce(comando) or titolo_e_testo(comando)
    programma = _programma_telegram()
    if not voce or not programma or sotto_prova():
        return None
    try:
        esito = esegui([*programma, "invia", *voce], check=False, timeout=TEMPO_NOTIFICA, capture_output=True, cwd=str(RADICE))
    except (OSError, subprocess.SubprocessError):
        return False
    return notifica_cliccabile.riuscito(esito)


_DOVE = {True: "l'avviso va solo a Telegram", False: "e Telegram non l'ha preso: avviso non mandato",
         None: "e manca anche Telegram: avviso non mandato"}


def manda(comando: list[str], esegui=None, **opzioni) -> bool:
    """Esegue il comando di notifica e dice se l'avviso è partito (sul Mac o su Telegram); con il vero subprocess
    dentro le prove non fa niente, e risponde di no."""
    from tools import ambiente_pulito, notifica_cliccabile

    comando = [ambiente_pulito.copri(parte) for parte in comando]  # S33: mai una password vera in un avviso
    esegui = esegui or subprocess.run
    if esegui not in _VERI:
        return notifica_cliccabile.riuscito(esegui(comando, **opzioni))
    if sotto_prova():
        return False
    try:
        sul_mac = _manda_cliccabile(comando, esegui, **opzioni)
    except OSError:  # niente notifiche del Mac su questo computer: l'avviso non deve perdersi per questo
        sul_mac = False
    su_telegram = verso_telegram(comando)
    if not sul_mac:
        print(f"notifica: {Path(comando[0]).name} qui non parte, {_DOVE[su_telegram]}", file=sys.stderr)
    elif su_telegram is False:
        print("notifica: arrivata sul Mac, ma Telegram non l'ha presa", file=sys.stderr)
    return bool(sul_mac or su_telegram)


def manda_ovunque(titolo: str, testo: str, esegui=subprocess.run, **opzioni) -> str:
    """Manda l'avviso dove questo computer può e dice dove: «mac», «telegram» o «nessuno». Mai un errore a chi chiama.

    Le `opzioni` sono per il programma che parte (per esempio Popen con le uscite spente)."""
    from tools import sistema

    if sistema.nome() != "mac" or not sistema.ha("osascript"):  # solo-mac: ok (scelta di sistema)
        return _solo_telegram(titolo, testo, esegui, opzioni)
    comando = ["osascript", "-e", "on run argv",  # solo-mac: ok (ramo del Mac)
               "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
               "-e", "end run", testo, titolo]
    try:
        return "mac" if manda(comando, esegui, **opzioni) else "nessuno"
    except (OSError, subprocess.SubprocessError):
        return "nessuno"


def _solo_telegram(titolo: str, testo: str, esegui, opzioni: dict) -> str:
    """L'avviso dove non ci sono le notifiche del Mac: la stessa strada di `verso_telegram`, anche con Popen."""
    from tools import ambiente_pulito, notifica_cliccabile

    if esegui in _VERI and sotto_prova():
        return "nessuno"
    titolo, testo = ambiente_pulito.copri(titolo), ambiente_pulito.copri(testo)  # S33
    programma = _programma_telegram()
    if not programma:
        print("notifica: Telegram non è configurato: avviso non mandato", file=sys.stderr)
        return "nessuno"
    if esegui is not subprocess.Popen:  # Popen non aspetta e non conosce le opzioni di run
        opzioni = {"check": False, "timeout": TEMPO_NOTIFICA, "capture_output": True}
    try:
        partito = notifica_cliccabile.riuscito(
            esegui([*programma, "invia", titolo, testo], cwd=str(RADICE), **opzioni))
    except (OSError, subprocess.SubprocessError):
        partito = False
    if not partito:
        print("notifica: Telegram non l'ha preso: avviso non mandato", file=sys.stderr)
        return "nessuno"
    print("notifica: avviso mandato solo su Telegram", file=sys.stderr)
    return "telegram"


def _manda_cliccabile(comando: list[str], esegui, **opzioni) -> bool:
    """Con terminal-notifier il clic apre il testo completo in Visual Studio Code; senza, il vecchio osascript.
    Vero se il programma è finito bene."""
    from tools import notifica_cliccabile

    if esegui is subprocess.run:  # Popen non aspetta: il tempo massimo vale solo per run
        opzioni["timeout"] = min(opzioni.get("timeout", TEMPO_NOTIFICA), TEMPO_NOTIFICA)
    nuovo = notifica_cliccabile.sostituisci(comando)
    try:
        if nuovo:
            try:
                return notifica_cliccabile.riuscito(esegui(nuovo, **opzioni))
            except OSError:
                pass
        return notifica_cliccabile.riuscito(esegui(comando, **opzioni))
    except subprocess.TimeoutExpired as scaduto:
        print(f"notifica: {Path(scaduto.cmd[0]).name} non è tornato entro {scaduto.timeout:g} secondi, vado avanti",
              file=sys.stderr)
        return False
