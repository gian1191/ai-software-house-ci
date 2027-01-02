"""Il sì di Titolare conta davvero: chi porta in `main` lo deve avere, e chi riceve `main` lo controlla (ordine O53).

Si accende con un foglio solo, `FOGLIO`, che può scrivere solo l'amministratore del computer: dentro c'è la chiave pubblica dei sì.
- Il foglio non c'è: spento, tutto è come prima.
- Il foglio c'è: in `main` scrive solo il portiere del progetto, con il sì. `tools/promuovi.py` fa tutti i suoi controlli e poi
  non spinge: lascia in `runs/` il nome della versione pronta. Mac e Oracle usano un `main` nuovo solo se ha il sì.
- Il foglio c'è ma non si legge: è un no.

Il sì viaggia dentro il messaggio della promozione, in una riga `Si-di-Titolare:`. Chi riceve rifà i conti da sé: la firma, la versione
di partenza, la versione di `sviluppo` scritta per intero nel titolo, e i file, uno per uno. Una firma vera su altri file non vale.
Pagina: docs/architettura/avvio-servizi.md, «Il sì obbligatorio».
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tools import portiere_si, promuovi
from tools.portiere_si import NonVale

FOGLIO = Path("/etc/si-per-main/firma-di-titolare.pub")
PUBBLICA = "7Wpld3iT33I5n5goQgkiMj9jtbxxhM4HCL4VXYOCx0c="  # quella del bot acceso il 2/1/2027: la scrive nel foglio chi accende
PRONTA = Path("runs") / "pronta-per-main.json"
RIGA = re.compile(r"^Si-di-Titolare: ([A-Za-z0-9+/=]+) ([A-Za-z0-9+/=]+)$", re.MULTILINE)
ASPETTA = "pronta per main, aspetta il sì di Titolare"

Git = Callable[..., str]  # le parole di un comando di git → quello che stampa; `NonLeggo` se non riesce


class NonLeggo(NonVale, RuntimeError):
    """Non si riesce a controllare. Vale come un no, ma forse passa da solo."""


def git_di(lancia: Callable[..., Any]) -> Git:
    """`lancia` prende le parole di git e risponde con codice e uscita."""
    def git(*parole: str) -> str:
        try:
            fatto = lancia(*parole)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as errore:
            raise NonLeggo(f"git non riesce a fare «{parole[0]}» ({type(errore).__name__})") from None
        if fatto.returncode != 0:
            raise NonLeggo(f"git non riesce a fare «{parole[0]}»")
        return str(fatto.stdout)
    return git


def chiave() -> bytes | None:
    """La chiave pubblica dei sì, oppure None se il sì obbligatorio è spento."""
    try:
        pubblica = base64.b64decode(FOGLIO.read_text(encoding="ascii").strip(), validate=True)
    except (OSError, ValueError):
        if not os.path.lexists(FOGLIO):
            return None
        pubblica = b""
    if len(pubblica) != 32:
        raise NonLeggo(f"il sì per main è obbligatorio, ma la chiave in {FOGLIO} non si legge")
    return pubblica


# --- il sì dentro la promozione -------------------------------------------------------------------------------------

def riga(testo: str, firma: str) -> str:
    """La riga da mettere in fondo al messaggio della promozione."""
    return f"Si-di-Titolare: {base64.b64encode(testo.encode()).decode()} {firma}"


def _file(git: Git, commit: str) -> set[tuple[str, str, str]]:
    """(tipo, contenuto, nome) di ogni file."""
    voci = [voce.partition("\t") for voce in git("ls-tree", "-r", "-z", commit).split("\0") if voce]
    return {(scheda.split()[0], scheda.split()[2], nome) for scheda, _, nome in voci}


def _da_portare(git: Git, punta: str) -> set[tuple[str, str, str]]:
    """I file che la promozione porta in `main` da quella punta di `sviluppo`, scelti come fa tools/promuovi.py."""
    regole = promuovi.leggi_regole(git("show", f"{punta}:{promuovi.MANIFESTO}"))
    return {voce for voce in _file(git, punta) if voce[0] not in promuovi.NON_FILE and promuovi.e_di_produzione(voce[2], *regole)}


def controlla_promozione(git: Git, commit: str, pubblica: bytes) -> None:
    """`NonVale` se quel salvataggio di `main` non è proprio ciò che Titolare ha firmato."""
    quando, genitori, messaggio = git("log", "-1", "--format=%ct%n%P%n%B", commit).split("\n", 2)
    titolo, righe = portiere_si.PROMOSSO.match(messaggio), RIGA.findall(messaggio)
    if not titolo or not portiere_si.COMMIT.fullmatch(titolo[1]) or len(genitori.split()) != 1 or not righe:
        raise NonVale("manca il sì di Titolare")
    try:
        testo = base64.b64decode(righe[-1][0], validate=True).decode()
        portiere_si.controlla(testo, righe[-1][1], pubblica, base=genitori, punta=titolo[1], adesso=float(quando))
    except (binascii.Error, ValueError, KeyError, TypeError, RecursionError):
        raise NonVale("il sì non si capisce") from None
    except ImportError:
        raise NonLeggo("manca la libreria che legge le firme") from None
    if _file(git, commit) != _da_portare(git, titolo[1]):
        raise NonVale("i file non sono quelli a cui Titolare ha detto sì")


def controlla_arrivo(git: Git, qui: str, arrivo: str, pubblica: bytes) -> None:
    """`NonVale` se da `qui`, che si usa già, non si può passare ad `arrivo`.

    Conta l'ultima versione con un sì vero dopo `qui`, o `qui` se non ce n'è: `arrivo` deve avere proprio i suoi file. Così passa il
    ripristino (tools/ripristino_main.py), che rimette l'ultima approvata con un salvataggio nuovo, e non passa una più vecchia."""
    if qui == arrivo:
        return
    buona, perche = qui, "manca il sì di Titolare"
    for commit in git("rev-list", "--first-parent", "--ancestry-path", arrivo, f"^{qui}").split():
        try:
            controlla_promozione(git, commit, pubblica)
        except NonLeggo:
            raise
        except NonVale as motivo:
            perche = str(motivo) if commit == arrivo else perche
            continue
        buona = commit
        break
    if _file(git, buona) != _file(git, arrivo):
        raise NonVale(perche)


# --- chi prepara la promozione --------------------------------------------------------------------------------------

def gia_pronta(punta: str, base: str) -> bool:
    """Vero se questa versione ha già passato i controlli e aspetta: non si rifanno."""
    try:
        dati = json.loads(PRONTA.read_text(encoding="utf-8"))
        return bool(dati["punta"] == punta and dati["base"] == base)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def consegna(punta: str, base: str) -> None:
    """Dice al portiere quale versione ha passato i controlli. Il foglio può solo farla chiedere, mai farla entrare."""
    PRONTA.parent.mkdir(exist_ok=True)
    nuovo = PRONTA.with_name(f"{PRONTA.name}.{os.getpid()}")
    nuovo.write_text(json.dumps({"punta": punta, "base": base}) + "\n", encoding="utf-8")
    nuovo.replace(PRONTA)


def richieste_finte(git: Git, punta: str, base: str, esegui: Callable[..., Any] = subprocess.run) -> str | None:
    """Perché il messaggio a Titolare direbbe il falso, o None.

    Il bot legge «Unisce la PR N» dal titolo, e un titolo lo scrive chiunque: qui si chiede a GitHub se quella richiesta è entrata in
    `sviluppo` proprio con quel salvataggio."""
    prima = portiere_si.PROMOSSO.match(git("log", "-1", "--format=%s", base))
    if not prima:
        return "l'ultimo salvataggio di main non è una promozione: non so che cosa entra"
    nuovi = ("log", "-z", "--first-parent")
    gruppo = f"{prima[1]}..{punta}"
    # Da sola, non accanto al titolo: un a capo nascosto qui dentro sposterebbe il titolo di una riga.
    if git(*nuovi, "--format=%e", gruppo).strip("\0\n"):  # git tradurrebbe il titolo, e il bot potrebbe leggerne un altro
        return "un salvataggio ha un messaggio scritto in un alfabeto suo: non so che cosa dice"
    for voce in filter(None, git(*nuovi, "--format=%H %s", gruppo).split("\0")):
        sha, _, titolo = voce.partition(" ")
        if not (richiesta := re.match(r"Unisce la PR (\d+):", titolo)):  # più largo del bot: un segno invisibile non deve bastare
            continue
        domanda = ["gh", "api", f"repos/{portiere_si.PROGETTO}/pulls/{richiesta[1]}", "--jq", '"\\(.merged) \\(.base.ref) \\(.merge_commit_sha)"']
        try:
            detto = esegui(domanda, capture_output=True, text=True, timeout=120, check=False)
        except (OSError, subprocess.SubprocessError):
            detto = None
        if detto is None or detto.returncode != 0:
            return f"GitHub non mi dice se la richiesta {richiesta[1]} è vera"
        if detto.stdout.strip() != f"true sviluppo {sha}":
            return f"il salvataggio {sha[:8]} dice di unire la richiesta {richiesta[1]}, ma GitHub dice di no"
    return None
