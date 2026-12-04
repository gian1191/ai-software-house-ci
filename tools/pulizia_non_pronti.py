"""Pulizia della fila: toglie gli ordini finiti «Servizi non pronti» o in errore il cui lavoro è inutile. Di base mostra soltanto."""

from __future__ import annotations

import argparse
import re
import subprocess
import time
from pathlib import Path
from typing import Callable

from tools import pulizia_fila
from tools.fila_casa import nome_ordine
from tools.percorsi_ordini import cartella_ordini

NON_PRONTI = "Servizi non pronti"
ORDINE_PR = re.compile(r"^rilavora-pr-(\d+)(?:\.txt)?$")


def ultimi_esiti(righe_stato: list[str]) -> dict[str, str]:
    """nome -> ultima riga «finito» (solo se è l'ultima riga di quel nome)."""
    ultime: dict[str, str] = {}
    for riga in righe_stato:
        if ":" in riga:
            nome, resto = riga.split(":", 1)
            ultime[nome.strip()] = resto.strip()
    return {n: r for n, r in ultime.items() if r.startswith("finito")}


def e_da_guardare(esito: str) -> bool:
    return NON_PRONTI in esito or "❌" in esito


def numero_pr(riga_fila: str) -> int | None:
    trovato = ORDINE_PR.match(riga_fila.strip())
    return int(trovato.group(1)) if trovato else None


def motivo_inutile(cartella: Path, riga: str, leggi: Callable[[str], str | None],
                   stato_pr: Callable[[int], str | None]) -> str:
    """Il motivo per cui l'ordine non serve più, oppure «» se serve ancora (nel dubbio serve)."""
    file = pulizia_fila._dentro_cartella(cartella, riga)
    if file is None or not file.is_file():
        return "il file dell'ordine non c'è più"
    numero = numero_pr(riga)
    if numero is not None and stato_pr(numero) == "MERGED":
        return f"la PR {numero} è già unita in main"
    fatto, motivo = pulizia_fila.gia_in_main(file.read_text(encoding="utf-8"), leggi)
    return motivo if fatto else ""


def da_togliere(cartella: Path, righe_stato: list[str], leggi, stato_pr) -> list[tuple[str, str]]:
    esiti = ultimi_esiti(righe_stato)
    fila = cartella / "fila.txt"
    if not fila.is_file():
        return []
    trovati: list[tuple[str, str]] = []
    viste: set[str] = set()
    for riga in fila.read_text(encoding="utf-8").splitlines():
        nome = riga.strip()
        if not nome or nome.startswith("#") or nome in viste:
            continue
        viste.add(nome)
        if not e_da_guardare(esiti.get(nome_ordine(nome), "")):
            continue
        motivo = motivo_inutile(cartella, nome, leggi, stato_pr)
        if motivo:
            trovati.append((nome, motivo))
    return trovati


def _stato_pr_gh(cwd: Path, esegui=subprocess.run) -> Callable[[int], str | None]:
    def stato(numero: int) -> str | None:
        try:
            esito = esegui(["gh", "pr", "view", str(numero), "--json", "state", "-q", ".state"],
                           cwd=str(cwd), capture_output=True, text=True)
        except FileNotFoundError:
            return None
        return esito.stdout.strip() if esito.returncode == 0 else None
    return stato


def passo(cwd: Path, oggi: str, applica: bool = False, leggi=None, stato_pr=None,
          esegui=subprocess.run, registra=None) -> list[str]:
    """Righe «Toglierei/Tolgo l'ordine X…». Con applica archivia (copia di sicurezza), toglie dalla fila e cancella."""
    cartella = cartella_ordini(cwd / "runs")
    percorso_stato = cartella / "fila-stato.txt"
    righe_stato = percorso_stato.read_text(encoding="utf-8").splitlines() if percorso_stato.is_file() else []
    trovati = da_togliere(cartella, righe_stato, leggi or pulizia_fila._leggi_da_main(cwd, esegui),
                          stato_pr or _stato_pr_gh(cwd, esegui))
    if not trovati:
        return []
    if not applica:
        return [f"Toglierei l'ordine {nome} dalla fila (non partito): {motivo}." for nome, motivo in trovati]
    tolti = pulizia_fila._applica(cartella, {nome for nome, _ in trovati}, oggi)
    righe = [f"Tolgo l'ordine {nome} dalla fila (non partito): {motivo} (copia in archivio-ordini-inutili-{oggi})."
             for nome, motivo in trovati if nome in tolti]
    if registra is None:
        from tools import pulizia_automatica
        registra = lambda r: pulizia_automatica.registra(cwd, r)  # noqa: E731
    registra(righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Toglie gli ordini «non pronti» o in errore già inutili")
    parser.add_argument("--esegui", action="store_true", help="Li toglie davvero (con copia di sicurezza)")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Nessun ordine da togliere.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
