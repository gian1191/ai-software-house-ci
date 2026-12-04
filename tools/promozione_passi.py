"""Racconta a schermo, passo per passo, cosa sta facendo `python -m tools.promuovi --pubblica`.

Segni: * in corso, ✓ fatto, - saltato o non ancora partito, X fermato o fallito. Qui si stampa soltanto:
i controlli restano quelli di promozione_ci, sonar_copertura e promozione_verifica.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path

from tools import ci_attesa, ci_verde

BATTITO = 30  # secondi tra due righe di avanzamento delle prove
MAX_ELENCO = 60  # fino a tanti file di test si scrive anche una riga per ciascuno
RIGA_PROVA = re.compile(r"^test\w* \((?:tests\.)?(test_\w+)\.")


def scrivi(testo: str) -> None:
    print(testo, flush=True)


def durata(secondi: float) -> str:
    minuti, resto = divmod(int(secondi), 60)
    return f"{minuti} min {resto} s" if minuti else f"{resto} s"


def passo(nome: str, funzione, controllo: bool = True):
    """Esegue un passo annunciandolo. Con controllo=True il valore restituito è il motivo del blocco (None: si va avanti)."""
    if funzione is None:
        scrivi(f"- {nome}: saltato")
        return None
    scrivi(f"* {nome} ...")
    inizio = time.monotonic()
    try:
        esito = funzione()
    except BaseException:
        scrivi(f"X {nome}: non riuscito ({durata(time.monotonic() - inizio)})")
        raise
    segno = "X" if controllo and esito else "✓"
    scrivi(f"{segno} {nome} ({durata(time.monotonic() - inizio)})")
    return esito


def _gh(argomenti: list[str], esegui):
    try:
        r = esegui(["gh", *argomenti], capture_output=True, text=True, timeout=30, check=False)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def segno(voce: dict) -> str:
    """Il segno di un job o di un suo passo, come li mostra `gh run watch`."""
    if voce.get("status") != "completed":
        return "*" if voce.get("status") == "in_progress" else "-"
    return {"success": "✓", "skipped": "-"}.get(str(voce.get("conclusion")), "X")


def righe_ci(commit: str, esegui=subprocess.run) -> list[str]:
    """Job e passi dei controlli di GitHub sul commit; lista vuota se gh non li dice (è solo un di più)."""
    righe: list[str] = []
    try:
        for giro in _gh(["run", "list", "--commit", commit, "--json", "databaseId"], esegui) or []:
            dati = _gh(["run", "view", str(int(giro["databaseId"])), "--json", "jobs"], esegui) or {}
            for job in dati.get("jobs", []):
                righe.append(f"    {segno(job)} {job['name']}")
                righe.extend(f"        {segno(p)} {p['name']}" for p in job.get("steps", []))
    except (KeyError, TypeError, ValueError, AttributeError):
        return []
    return righe


def aspetta_ci(commit: str, aspetta=ci_attesa.aspetta_verde, stato=ci_verde.stato_ci, righe=righe_ci) -> str:
    """Come ci_attesa.aspetta_verde, ma a ogni controllo dice a che punto sono i job di GitHub."""
    viste: list[str] = []

    def con_dettaglio(c: str) -> str:
        esito = stato(c)
        nuove = righe(c)
        if nuove and nuove != viste:
            viste[:] = nuove
            scrivi("\n".join(nuove))
        elif esito not in (ci_verde.VERDE, ci_verde.ROSSO):
            scrivi(f"    controlli di GitHub su {c[:8]}: {esito.replace('_', ' ')}, aspetto")
        return esito

    return aspetta(commit, stato=con_dettaglio)


class Avanzamento:
    """Tiene il conto delle prove leggendo le righe di `unittest -v`."""

    def __init__(self, totale: int):
        self.totale = totale
        self.prove = 0
        self.file: list[str] = []

    def riga(self, testo: str) -> None:
        if trovato := RIGA_PROVA.match(testo):
            self.prove += 1
            nome = trovato[1]
            if nome not in self.file:
                self.file.append(nome)
                if self.totale <= MAX_ELENCO:
                    scrivi(f"    * {nome} ({len(self.file)} di {self.totale})")
        if testo.rstrip().endswith(("... FAIL", "... ERROR")):
            scrivi(f"    X {testo.strip()}")

    def uscita(self, testo: str) -> None:
        if testo.startswith(("⏳", "⚠️")):  # la coda di load_guard: altrimenti l'attesa resta muta
            scrivi(f"    {testo.strip()}")

    def punto(self, secondi: float) -> str:
        if not self.prove:
            return f"    * da {durata(secondi)}: nessuna prova ancora finita (in coda o in avvio)"
        return (f"    * da {durata(secondi)}: {self.prove} prove fatte, "
                f"file {len(self.file)} di {self.totale} ({self.file[-1]})")


def _leggi(canale, raccolta: list[str], guarda) -> None:
    for riga in canale:
        raccolta.append(riga)
        guarda(riga)


def lancia_prove(cmd: list[str], cwd: str, timeout: float, battito: float = BATTITO) -> subprocess.CompletedProcess:
    """Come subprocess.run con capture_output, ma scrive l'avanzamento mentre le prove girano."""
    intera = "discover" in cmd
    totale = len(list(Path(cwd, "tests").glob("test*.py"))) if intera else sum(a.startswith("tests.") for a in cmd)
    scrivi(f"    prove: {'suite intera' if intera else 'solo quelle dei file cambiati'}, {totale} file di test")
    conto = Avanzamento(totale)
    uscita: list[str] = []
    errori: list[str] = []
    inizio = time.monotonic()
    with subprocess.Popen([*cmd, "-v"], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, errors="replace") as processo:
        lettori = [threading.Thread(target=_leggi, args=(processo.stdout, uscita, conto.uscita), daemon=True),
                   threading.Thread(target=_leggi, args=(processo.stderr, errori, conto.riga), daemon=True)]
        for lettore in lettori:
            lettore.start()
        try:
            while True:
                restano = timeout - (time.monotonic() - inizio)
                if restano <= 0:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                try:
                    processo.wait(timeout=min(battito, restano))
                    break
                except subprocess.TimeoutExpired:
                    scrivi(conto.punto(time.monotonic() - inizio))
        finally:
            if processo.poll() is None:
                processo.kill()
        for lettore in lettori:
            lettore.join(max(0.0, timeout - (time.monotonic() - inizio)))
    scrivi(f"    prove finite in {durata(time.monotonic() - inizio)}: {conto.prove} fatte")
    return subprocess.CompletedProcess(cmd, processo.returncode, "".join(uscita), "".join(errori))


def esegui_con_avanzamento(cmd: list[str], *args, **kwargs):
    """Da passare a promozione_verifica.verifica al posto di subprocess.run."""
    if cmd[:2] == ["git", "archive"]:
        scrivi("    estraggo i file da promuovere")
    elif "compileall" in cmd:
        scrivi("    controllo che il codice si legga")
    if "tools.load_guard" not in cmd:
        return subprocess.run(cmd, *args, **kwargs)
    return lancia_prove(cmd, kwargs["cwd"], kwargs["timeout"])
