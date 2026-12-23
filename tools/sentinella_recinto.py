"""La sentinella del recinto: ogni giorno prova i fogli di tests/ uno per volta nel recinto (ordine S22).

La misura delle righe nuove (tools/sonar_copertura.py) gira nel recinto: una prova che lì cade la ferma. Una prova così
si scopriva solo al primo lavoro che toccava quel file, anche settimane dopo. Qui si scopre il giorno stesso: se un
foglio cade nel recinto e non si salta con il segno di tests/nel_recinto.py, suona il campanello di tools/misura_rotta.py.

La chiama la pulizia della casa (tools/pulizia_tutta.py), che passa ogni pochi minuti e fa anche la promozione: per non
fermarla, ogni passaggio prova pochi fogli (SECONDI_PER_GIRO) e il giro intero si completa nella giornata. Ogni foglio
prende il posto «suite» di tools/load_guard.py; se è occupato, o se il computer è carico, si smette e si riprova dopo.
Si prova la copia pubblica di sviluppo, la stessa che usa la misura. Dove il recinto non c'è (cloud, Linux) non fa niente.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from tools import ambiente_pulito, load_guard, misura_rotta, recinto, sistema, sonar_copertura

RAMO = "origin/sviluppo"
STATO = "sentinella-recinto.json"  # in runs/ della casa: il giorno, i fogli già provati, quelli caduti, i secondi, se il giro è finito
SECONDI_PER_GIRO = 120  # dopo questi secondi non comincia un altro foglio
ATTESA_FOGLIO = 1800  # un foglio che non finisce non deve fermare la pulizia per sempre
SENZA_PROVE = 5  # unittest esce così se nel foglio non c'è nessuna prova


def _leggi(stato: Path, oggi: str) -> dict:
    """Lo stato di oggi; un giorno nuovo, o un foglio di stato che manca o è rovinato, riparte da zero."""
    nuovo = {"giorno": oggi, "fatti": [], "caduti": [], "secondi": 0, "finito": False}
    try:
        dati = json.loads(stato.read_text(encoding="utf-8"))
        return {**nuovo, **dati} if dati["giorno"] == oggi else nuovo
    except (OSError, ValueError, KeyError, TypeError):
        return nuovo


def _scrivi(stato: Path, dati: dict) -> None:
    stato.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = stato.with_name(stato.name + ".nuovo")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    provvisorio.replace(stato)


def prova_nel_recinto(foglio: str, copia: Path, esegui=subprocess.run) -> str | None:
    """None se il foglio sta in piedi nel recinto; altrimenti quello che ha scritto.

    L'uscita va in un file, non in un tubo: un programma lasciato acceso terrebbe aperto il tubo oltre il tempo massimo.
    Anche un foglio che lascia acceso un programma che non si spegne è un foglio caduto, non un recinto che manca."""
    try:
        return _lancia(foglio, copia, esegui)
    except recinto.ProgrammaRimastoAcceso as errore:
        return f"ProgrammaRimastoAcceso: {errore}"


def _lancia(foglio: str, copia: Path, esegui) -> str | None:
    with recinto.chiuso([sys.executable, "-m", "unittest", f"tests.{Path(foglio).stem}"], copia) as dentro:
        ambiente = {**ambiente_pulito.ambiente(dentro.casa_finta), "LOAD_GUARD_OFF": "1"}
        registro = dentro.provvisoria / "uscita-della-prova.txt"
        with registro.open("w", encoding="utf-8") as uscita:
            try:
                codice = esegui(dentro.argv, cwd=copia, env=ambiente, stdout=uscita, stderr=subprocess.STDOUT,
                                timeout=ATTESA_FOGLIO, check=False).returncode
            except subprocess.TimeoutExpired:
                return f"TimeoutError: il foglio non ha finito in {ATTESA_FOGLIO // 60} minuti"
        return None if codice in (0, SENZA_PROVE) else registro.read_text(encoding="utf-8", errors="replace")


def _un_foglio(foglio: str, copia: Path, prova) -> tuple[bool, str | None]:
    """(provato, uscita se è caduto). Non aspetta mai in coda: se il posto è preso o il computer è carico, falso."""
    posto = load_guard._try_take("suite")
    if posto is None:
        return False, None
    try:
        if load_guard.busy_reason():
            return False, None
        return True, prova(foglio, copia)
    finally:
        posto.kind = "sentinella"  # le durate corte di qui non devono falsare la stima della coda delle suite vere
        posto.release()


def _giro(cwd: Path, copia: Path, dati: dict, prova, orologio) -> list[str]:
    """Prova i fogli che mancano finché c'è tempo; le righe da scrivere nel registro della pulizia."""
    righe = []
    inizio = orologio()
    da_fare = [f"tests/{f.name}" for f in sorted((copia / "tests").glob("test_*.py")) if f"tests/{f.name}" not in dati["fatti"]]
    if not da_fare and dati["fatti"]:  # l'ultimo foglio che mancava non c'è più: il giro è finito lo stesso
        dati["finito"] = True
        _scrivi(cwd / "runs" / STATO, dati)
    for foglio in da_fare:
        partenza = orologio()
        if partenza - inizio >= SECONDI_PER_GIRO:
            break
        provato, uscita = _un_foglio(foglio, copia, prova)
        if not provato:
            break
        dati["finito"] = foglio == da_fare[-1]
        dati["fatti"].append(foglio)
        dati["secondi"] += round(orologio() - partenza, 1)
        if uscita is not None:
            errore = misura_rotta.primo_errore(uscita)
            dati["caduti"].append(foglio)
            misura_rotta.avvisa([foglio], errore, misura_rotta.DILLO, cwd / "runs" / misura_rotta.REGISTRO,
                                misura_rotta.prima_prova(uscita))
            righe.append(f"Sentinella del recinto: {foglio} cade nel recinto e non ha il segno «{misura_rotta.SERVE_FUORI}»"
                         f" ({errore}).")
        if dati["finito"]:
            righe.append(f"Sentinella del recinto: giro di oggi finito, {len(dati['fatti'])} fogli in "
                         f"{dati['secondi'] / 60:.0f} minuti, {len(dati['caduti'])} caduti.")
        _scrivi(cwd / "runs" / STATO, dati)
    return righe


def passo(cwd: Path, oggi: str, applica: bool = False, prova=prova_nel_recinto, orologio=time.monotonic) -> list[str]:
    """Un passaggio della pulizia: qualche foglio in più, finché oggi non li ha provati tutti."""
    if not applica or sistema.nome() != "mac" or os.environ.get("LOAD_GUARD_OFF") == "1":
        return []
    dati = _leggi(cwd / "runs" / STATO, oggi)
    if dati["finito"] or load_guard.busy_reason():
        return []
    try:
        with sonar_copertura.copia_pubblica(cwd, RAMO, RAMO) as copia:
            return _giro(cwd, copia, dati, prova, orologio)
    except recinto.RecintoMancante as errore:
        misura_rotta.avvisa([], f"recinto: {errore}", misura_rotta.DILLO, cwd / "runs" / misura_rotta.REGISTRO)
        return [f"Sentinella del recinto: il recinto non si accende ({errore})."]
