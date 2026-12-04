"""Svuota il cestino delle sessioni: toglie le cartelle runs/cestino-sessioni/AAAAMMGG più vecchie di GIORNI giorni.

Di base mostra soltanto («Toglierei…»); con applica cancella davvero. Mai la cartella di oggi o dei giorni recenti.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from tools import pulizia_automatica, sessioni_superate, sessioni_superate_giro

GIORNI = 7


def sessione_protetta(sessione: str, cwd: Path, esegui=subprocess.run) -> bool:
    """True se la sessione ha ancora un ramo (locale o su GitHub) con PR aperta o con lavoro non in main.

    Senza ramo non c'è niente da salvare. Nel dubbio (gh non risponde) è protetta.
    """
    ramo = sessioni_superate.PREFISSO + sessione
    esiste = any(
        esegui(["git", "rev-parse", "--verify", "--quiet", rif], cwd=cwd, capture_output=True, text=True).returncode == 0
        for rif in (ramo, "origin/" + ramo)
    )
    if not esiste:
        return False
    if sessioni_superate_giro._pr_aperta(ramo, esegui) is not None:
        return True
    return not sessioni_superate.in_main_git(sessione, esegui)


def da_svuotare(cwd: Path, oggi: str, giorni: int = GIORNI, protetta=None) -> list[tuple[Path, int]]:
    """(cartella, numero di sessioni) delle cartelle del cestino più vecchie di `giorni` giorni. `oggi` = AAAAMMGG.

    Una cartella con anche una sola sessione protetta (`protetta(nome) -> bool`) non si tocca."""
    if protetta is None:
        def protetta(nome: str) -> bool:
            return sessione_protetta(nome, cwd)
    cestino = cwd / "runs" / "cestino-sessioni"
    if not cestino.is_dir():
        return []
    try:
        adesso = datetime.strptime(oggi, "%Y%m%d")
    except ValueError:
        return []
    trovate: list[tuple[Path, int]] = []
    for cartella in sorted(cestino.iterdir()):
        if not cartella.is_dir() or len(cartella.name) != 8 or not cartella.name.isdigit():
            continue
        try:
            giorno = datetime.strptime(cartella.name, "%Y%m%d")
        except ValueError:
            continue
        if (adesso - giorno).days >= giorni:
            nomi = [voce.name for voce in cartella.iterdir() if voce.is_dir()]
            if any(protetta(nome) for nome in nomi):
                continue
            sessioni = len(nomi)
            trovate.append((cartella, sessioni))
    return trovate


def passo(cwd: Path, oggi: str, applica: bool = False, giorni: int = GIORNI, registra=None, protetta=None) -> list[str]:
    """Righe «Toglierei/Svuoto la cartella del cestino X (N sessioni): più vecchia di G giorni.»"""
    righe: list[str] = []
    for cartella, sessioni in da_svuotare(cwd, oggi, giorni, protetta):
        testo = f"la cartella del cestino {cartella.name} ({sessioni} sessioni): più vecchia di {giorni} giorni."
        if not applica:
            righe.append(f"Toglierei {testo}")
            continue
        try:
            shutil.rmtree(cartella)
            righe.append(f"Svuoto {testo}")
        except OSError as errore:
            righe.append(f"Non ho potuto svuotare {testo} ({errore})")
    if applica and righe:
        (registra or (lambda r: pulizia_automatica.registra(cwd, r)))(righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Svuota il cestino delle sessioni più vecchio di 7 giorni")
    parser.add_argument("--esegui", action="store_true", help="Cancella davvero")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Niente da svuotare.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
