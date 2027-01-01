"""Un lavoro dell'ufficio dice se manca la prova con l'iPhone finto (ordine O49).

    python -m tools.manca_iphone stato [punta]    # «iPhone finto: provato», «da provare sul Mac» o «non serve»
    python -m tools.manca_iphone elenco           # i lavori dell'ufficio non ancora in main che lo aspettano
    python -m tools.manca_iphone segna <punta>    # sul Mac, DOPO aver provato quella punta sull'iPhone finto

L'iPhone finto di Apple c'è solo sul Mac. L'esito è un bollino di GitHub sul salvataggio provato: vale solo per quella
punta, e la prova nel browser (tools/telefono_di_prova.py) non lo scrive. Il bollino è la parola di chi lo segna.
Fuori dal Mac, senza bollino il lavoro non va in `main` (lo chiede tools/promuovi.py); sul Mac avvisa soltanto, fino al
cambio su Oracle. Nel dubbio (GitHub non risponde) vale «da provare». `sviluppo` non si ferma mai.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from tools import workspace

CONTESTO = "iPhone finto"
PROVATO = "iPhone finto: provato"
DA_PROVARE = "iPhone finto: da provare sul Mac"
NON_SERVE = "iPhone finto: non serve"
PAGINE = ("templates/office", "tools/visual_office.py", "tools/static_unico.py")  # le pagine e ciò che le disegna
_PROMOSSO = re.compile(r"Promozione da sviluppo ([0-9a-f]{7,40})\b")


def _git(cartella: Path | str, *argomenti: str) -> str:
    fatto = workspace.lancia_git(Path(cartella), *argomenti, text=True)
    if fatto.returncode != 0:
        raise ValueError(f"git {argomenti[0]}: {fatto.stderr.strip()}")
    return fatto.stdout.strip()


def _gh(argomenti: list[str], cartella: Path | str, esegui) -> str | None:
    """Che cosa risponde GitHub, o None se non risponde."""
    try:
        fatto = esegui(["gh", "api", *argomenti], cwd=str(cartella), capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return fatto.stdout if fatto.returncode == 0 else None


def tocca_ufficio(punta: str, base: str, cartella: Path | str = ".", git=None) -> bool:
    """Vero se fra `base` e `punta` cambiano le pagine dell'ufficio. Un file spostato conta da tutte e due le parti.

    `git`: chi lancia git, se chi chiama ne ha già uno (la promozione)."""
    argomenti = ["diff", "--no-renames", "--name-only", base, punta, "--", *PAGINE]
    nomi = git(argomenti) if git else _git(cartella, *argomenti)
    return any(n == p or n.startswith(f"{p}/") for n in nomi.splitlines() for p in PAGINE)


def provato(punta: str, cartella: Path | str = ".", esegui=subprocess.run, git=None) -> bool:
    """Vero solo se l'ultimo bollino «iPhone finto» di QUESTA punta è verde e dice «provato»."""
    argomenti = ["rev-parse", "--verify", f"{punta}^{{commit}}"]
    sha = (git(argomenti) if git else _git(cartella, *argomenti)).strip()
    risposta = _gh([f"repos/{{owner}}/{{repo}}/commits/{sha}/statuses?per_page=100"], cartella, esegui)
    try:
        bollini = [b for b in json.loads(risposta or "[]") if b["context"] == CONTESTO]  # il più nuovo è il primo
        return bool(bollini) and bollini[0]["state"] == "success" and bollini[0]["description"] == PROVATO
    except (ValueError, KeyError, TypeError):
        return False


def stato(punta: str, base: str, cartella: Path | str = ".", esegui=subprocess.run, git=None) -> str:
    if not tocca_ufficio(punta, base, cartella, git):
        return NON_SERVE
    return PROVATO if provato(punta, cartella, esegui, git) else DA_PROVARE


def motivo(punta: str, base: str, sistema: str = sys.platform, cartella: Path | str = ".", esegui=subprocess.run,
           scrivi: Callable[[str], object] = print, git=None) -> str | None:
    """Perché `punta` non può andare in `main`, o None. Sul Mac scrive la frase ma non ferma."""
    esito = stato(punta, base, cartella, esegui, git)
    if esito != DA_PROVARE:
        return None
    if sistema == "darwin":
        scrivi(DA_PROVARE)
        return None
    return (f"{DA_PROVARE}: accendi il Mac, prova l'ufficio di {punta[:8]} sull'iPhone finto, "
            f"poi «python -m tools.manca_iphone segna {punta[:8]}»")


def indietro(punta: str, base: str, cartella: Path | str = ".", esegui=subprocess.run) -> list[str]:
    """I lavori dell'ufficio che aspettano l'iPhone finto. Si rilegge da git e GitHub: un riavvio non perde niente."""
    if stato(punta, base, cartella, esegui) != DA_PROVARE:
        return []
    ultima = _PROMOSSO.search(_git(cartella, "log", "-1", "--extended-regexp", "--grep=^Promozione da sviluppo ",
                                   "--format=%s", base))
    da = ultima.group(1) if ultima else base
    return _git(cartella, "log", "--first-parent", "--format=%h %s", f"{da}..{punta}", "--", *PAGINE).splitlines()


def segna(punta: str, sistema: str = sys.platform, ambiente: Mapping[str, str] = os.environ,
          cartella: Path | str = ".", esegui=subprocess.run) -> str:
    """Scrive il bollino. Solo sul Mac con un iPhone finto scelto: altrove quella prova non si può fare."""
    if sistema != "darwin" or not ambiente.get("IOS_SIMULATOR_UDID"):
        raise ValueError("si segna solo sul Mac, con l'iPhone finto scelto (IOS_SIMULATOR_UDID)")
    sha = _git(cartella, "rev-parse", "--verify", f"{punta}^{{commit}}")
    if _gh(["-X", "POST", f"repos/{{owner}}/{{repo}}/statuses/{sha}", "-f", "state=success",
            "-f", f"context={CONTESTO}", "-f", f"description={PROVATO}"], cartella, esegui) is None:
        raise ValueError("GitHub non ha accettato il bollino: riprova")
    return f"{PROVATO} ({sha[:8]})"


def main(argomenti: list[str] | None = None, cartella: Path | str = ".", esegui=subprocess.run,
         scrivi: Callable[[str], object] = print, sistema: str = sys.platform,
         ambiente: Mapping[str, str] = os.environ) -> int:
    """0 a posto, 3 manca l'iPhone finto, 2 comando sbagliato o non riuscito."""
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    base, sviluppo = "origin/main", "origin/sviluppo"
    try:
        if argomenti[:1] == ["stato"] and len(argomenti) <= 2:
            esito = stato(argomenti[1] if len(argomenti) == 2 else sviluppo, base, cartella, esegui)
            scrivi(esito)
            return 3 if esito == DA_PROVARE else 0
        if argomenti == ["elenco"]:
            righe = indietro(sviluppo, base, cartella, esegui)
            scrivi("\n".join([DA_PROVARE, *righe]) if righe else "Nessun lavoro dell'ufficio aspetta l'iPhone finto.")
            return 3 if righe else 0
        if argomenti[:1] == ["segna"] and len(argomenti) == 2:
            scrivi(segna(argomenti[1], sistema, ambiente, cartella, esegui))
            return 0
    except ValueError as errore:
        scrivi(f"Non fatto: {errore}")
        return 2
    scrivi(__doc__ or "")
    return 2


if __name__ == "__main__":
    sys.exit(main())
