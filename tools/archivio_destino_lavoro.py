"""Cosa si sa di un lavoro archiviato: testo, modifiche, se c'è già, quale destino ha avuto."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from tools import archivio_ordine_sostituito as sostituito
from tools import spezzatore
from tools import pulizia_sessioni_archivia as pa
from tools.percorsi_ordini import cartella_ordini
from tools.ramo_base import riferimento
from tools.rilancio_non_approvata import task_originale

DESTINI = "pulizia-archivio-destini.json"
TESTI = "pulizia-archivio-testi"


def leggi_destini(runs: Path) -> dict:
    try:
        dati = json.loads((runs / DESTINI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def scrivi_file(percorso: Path, testo: str) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = percorso.with_name(percorso.name + ".nuovo")
    provvisorio.write_text(testo, encoding="utf-8")
    os.replace(provvisorio, percorso)


def segna(runs: Path, sessione: str, **dati) -> None:
    tutti = leggi_destini(runs)
    tutti[sessione] = {**tutti.get(sessione, {}), **dati}
    scrivi_file(runs / DESTINI, json.dumps(tutti, ensure_ascii=False, indent=1))


def testo_lavoro(runs: Path, sessione: str, ordine: str) -> str:
    """Il testo del lavoro: copia salvata, file dell'ordine (anche archiviato) o registro della sessione."""
    cartella = cartella_ordini(runs)
    file: list[Path | None] = [runs / TESTI / f"{sessione}.txt"]
    if ordine:
        file.append(spezzatore.trova_file(cartella, ordine))
        file += sorted(cartella.glob(f"archivio-ordini-*/{ordine}.txt"))
    for percorso in file:
        if percorso is not None and percorso.is_file():
            return percorso.read_text(encoding="utf-8", errors="replace")
    for base in [runs, *sorted(runs.glob("cestino-sessioni/*"))]:
        testo = task_originale(base, sessione)
        if testo:
            return testo
    return ""


def percorso_patch(runs: Path, sessione: str) -> Path:
    return (runs / "pulizia-archivio-patch" / f"{sessione}.patch").resolve()


def gia_dentro(cwd: Path, patch: Path, esegui=subprocess.run) -> bool:
    """Vero se togliendo la patch da sviluppo tutto torna: le sue modifiche ci sono già. Nel dubbio no."""
    if not patch.is_file() or not patch.stat().st_size:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        extra = {"cwd": str(cwd), "capture_output": True, "text": True,
                 "env": {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "indice")}}
        if esegui(["git", "read-tree", riferimento()], **extra).returncode != 0:
            return False
        return esegui(["git", "apply", "--cached", "--reverse", "--check", str(patch)], **extra).returncode == 0


def gia_fatto(cwd: Path, voce: dict, righe_stato: list[str], esegui) -> str:
    ordine, cartella = voce["ordine"], cartella_ordini(cwd / "runs")
    if gia_dentro(cwd, percorso_patch(cwd / "runs", voce["sessione"]), esegui):
        return "le sue modifiche sono già nel codice"
    if not ordine:
        return ""
    ultime = [r for r in righe_stato if r.startswith(f"{ordine}:")]
    if ultime and "✅" in ultime[-1]:
        return "l'ordine risulta approvato"
    if pa._spezzato(cartella, ordine, righe_stato):
        return "l'ordine è già stato spezzato"
    if pa.ordine_pubblicato(cartella, ordine, pa._leggi_ramo(cwd, riferimento(), esegui)):
        return "il lavoro dell'ordine è già nel codice"
    return sostituito.sostituito_in_fila(cartella, ordine)


def caso_di(cwd: Path, voce: dict, righe_stato: list[str]) -> dict:
    """Tutto quello che serve alle regole, tranne «fatto» e «in_fila» che restano vuoti."""
    runs, sessione, ordine = cwd / "runs", voce["sessione"], voce["ordine"]
    destini = leggi_destini(runs)
    gia = bool(ordine) and (ordine in pa.gia_rimessi(runs) or any(
        d.get("ordine") == ordine and d.get("chiuso") for n, d in destini.items() if n != sessione))
    patch = percorso_patch(runs, sessione)
    return {"fatto": "", "in_fila": False, "ordine": ordine, "righe_stato": righe_stato, "gia_rifatto": gia,
            "testo": testo_lavoro(runs, sessione, ordine),
            "patch": patch.read_text(encoding="utf-8", errors="replace") if patch.is_file() else "",
            "tentativi": int(destini.get(sessione, {}).get("tentativi", 0))}
