"""I programmi che servono alla casa, uguali sul Mac e su Oracle, e che cosa manca o è vecchio (ordine O20).

Regola di Titolare (27/12/2026): prima di installare qualcosa sul Mac si studia se esiste ed è gratis anche per Linux
Arm. Il risultato si scrive qui sotto, con uno dei tre verdetti. `python -m tools.pronto_per` legge questo foglio:
dice se un programma è più vecchio di quello voluto e, sul Mac, se ce n'è uno che il foglio non conosce.
Qui non si installa e non si aggiorna mai niente.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from importlib import metadata
from pathlib import Path

from tools import ambiente_pulito

RADICE = Path(__file__).resolve().parent.parent
UGUALE, DIFFERENZA, SOLO_MAC = "uguale sui due", "va bene con una differenza", "solo Mac"
ATTESA = 60  # secondi al massimo per ogni domanda

# Programma → (comando che dice la versione, versione minima voluta). Si alzano insieme, per i due computer.
VERSIONI = {
    "Python": ((str(RADICE / ".venv" / "bin" / "python"), "--version"), "3.14.0"),
    "Node.js": (("node", "--version"), "24.24.0"),
    "gh (GitHub)": (("gh", "--version"), "2.108.0"),
    "Claude": (("claude", "--version"), "2.1.346"),
}

# Nome del programma (o della libreria messa a mano) → (verdetto, perché)
CONOSCIUTI = {
    "gh": (UGUALE, "c'è gratis per Linux Arm"),
    "deno": (UGUALE, "c'è gratis per Linux Arm"),
    "ffmpeg": (UGUALE, "c'è gratis per Linux Arm"),
    "oci-cli": (UGUALE, "è in Python"),
    "python@3.12": (UGUALE, "su Ubuntu è quello di sistema"),
    "tailscale-app": (UGUALE, "su Linux si chiama tailscale, senza finestra"),
    "npm": (UGUALE, "arriva con Node"),
    "corepack": (UGUALE, "arriva con Node"),
    "@anthropic-ai/claude-code": (UGUALE, "c'è per Linux Arm"),
    "ghidra": (DIFFERENZA, "è in Java; alcuni suoi pezzi per Linux Arm vanno controllati prima di usarlo lì"),
    "appium": (DIFFERENZA, "parte anche su Linux, ma l'iPhone finto di Apple c'è solo sul Mac"),
    "playwright": (DIFFERENZA, "su Linux servono anche le librerie di sistema del browser (ordine O19)"),
    "terminal-notifier": (SOLO_MAC, "sono le notifiche del Mac; su Oracle gli avvisi vanno a Telegram"),
    "xcodegen": (SOLO_MAC, "prepara i progetti di Xcode, che c'è solo sul Mac"),
    "macfuse": (SOLO_MAC, "Linux ha già il suo pezzo uguale nel sistema"),
}
DI_PYTHON = ("pip", "setuptools", "wheel")  # ci sono in ogni cartella .venv


def _uscita(comando, esegui) -> str:
    try:
        esito = esegui(list(comando), capture_output=True, text=True, timeout=ATTESA, check=False,
                       env=ambiente_pulito.per_node(os.environ))
    except (OSError, subprocess.SubprocessError):
        return ""
    return esito.stdout if esito.returncode == 0 else ""


def _numeri(testo: str) -> tuple[int, ...]:
    """Il primo numero di versione del testo: almeno due numeri uniti da un punto."""
    for gruppo in re.findall(r"[0-9.]+", testo):
        pezzi = gruppo.strip(".").split(".")
        if len(pezzi) > 1 and all(pezzi):
            return tuple(map(int, pezzi))
    return ()


def vecchi(esegui=subprocess.run, versioni=None) -> list[str]:
    """Una frase per ogni programma più vecchio di quello voluto. Chi non risponde non conta: lo dice già `pronto_per`."""
    righe = []
    for nome, (comando, voluta) in (VERSIONI if versioni is None else versioni).items():
        trovata = _numeri(_uscita(comando, esegui))
        if trovata and trovata < _numeri(voluta):
            righe.append(f"{nome} è vecchio: qui c'è {'.'.join(map(str, trovata))}, serve almeno {voluta}")
    return righe


def _di_npm(testo: str) -> list[str]:
    try:
        return list(json.loads(testo or "{}").get("dependencies", {}))
    except (ValueError, AttributeError):
        return []


def _normale(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def _installate() -> dict[str, set[str]]:
    """Le librerie di questo Python, ognuna con quelle che si porta dietro."""
    return {_normale(pacchetto.metadata["Name"]): {_normale(re.split(r"[^\w.-]", voce, maxsplit=1)[0]) for voce in pacchetto.requires or ()}
            for pacchetto in metadata.distributions() if pacchetto.metadata["Name"]}


def librerie_a_mano(foglio: Path = RADICE / "requirements-ci.txt", installate: dict[str, set[str]] | None = None) -> list[str]:
    """Le librerie di Python messe a mano: l'elenco bloccato del progetto non le nomina e nessun'altra se le porta dietro."""
    try:
        elenco = foglio.read_text(encoding="utf-8")
    except OSError:
        return []
    volute = {_normale(nome) for nome in re.findall(r"^([A-Za-z0-9][\w.-]*)(?:\[[^\]]*\])?==", elenco, re.M)}
    installate = _installate() if installate is None else installate
    portate = {figlia for figlie in installate.values() for figlia in figlie}
    return sorted(set(installate) - volute - portate - set(DI_PYTHON))


def sconosciuti(esegui=subprocess.run, librerie=librerie_a_mano) -> list[str]:
    """I programmi messi sul Mac che nessuno ha ancora studiato per Oracle."""
    trovati = [riga.strip() for comando in (("brew", "leaves", "--installed-on-request"), ("brew", "list", "--cask", "-1"))
               for riga in _uscita(comando, esegui).splitlines()]
    trovati += _di_npm(_uscita(("npm", "ls", "-g", "--depth=0", "--json"), esegui))
    trovati += librerie()
    return sorted({nome for nome in trovati if nome} - set(CONOSCIUTI))


def avvisi(sistema: str, esegui=subprocess.run, librerie=librerie_a_mano) -> list[str]:
    """Le frasi per `pronto_per`: programmi vecchi e, sul Mac, programmi mai studiati per Oracle."""
    righe = vecchi(esegui)
    if sistema == "mac" and (nuovi := sconosciuti(esegui, librerie)):
        righe.append(f"sul Mac ci sono programmi mai studiati per Oracle: {', '.join(nuovi)}. "
                     "Vanno scritti in tools/programmi_voluti.py con il loro verdetto")
    return righe
