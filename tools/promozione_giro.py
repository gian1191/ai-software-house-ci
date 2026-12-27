"""Promozione a giro: porta in main i file di produzione di sviluppo, al massimo una volta ogni 10 minuti e solo se sono cambiati.

Lavora solo quando la casa pubblica su sviluppo (interruttore in runs/ramo-base.txt). Con main come ramo base non fa niente.
"""

from __future__ import annotations

import functools
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from dotenv import dotenv_values

from tools import (promozione_ci, promozione_pr, promozione_pubblica, promozione_verifica, promuovi, sonar_conteggio,
                   sonar_copertura)
from tools.ramo_base import ramo_base

INTERVALLO = 600  # secondi tra due promozioni
SVILUPPO = "sviluppo"
PROMOZIONI = ("Promozione da sviluppo", "Promozione sviluppo")  # i commit che la promozione stessa lascia in main
FILE_ULTIMA = "promozione-ultima.txt"


def _ultima(cartella: Path) -> float:
    try:
        return float((Path(cartella) / "runs" / FILE_ULTIMA).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0.0


def _ricorda(cartella: Path, ora: float) -> None:
    percorso = Path(cartella) / "runs" / FILE_ULTIMA
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(f"{ora}\n", encoding="utf-8")
    except OSError:
        pass


def main_ha_lavoro_non_in_sviluppo(cartella: Path, esegui=subprocess.run) -> bool:
    """Vero se main ha commit che sviluppo non ha e che non sono promozioni: promuovere li cancellerebbe."""
    r = esegui(["git", "log", "origin/main", "--not", "origin/sviluppo", "--format=%s"],
               cwd=str(cartella), capture_output=True, text=True)
    if r.returncode != 0:
        return True  # nel dubbio non si promuove
    return any(riga and not riga.startswith(PROMOZIONI) for riga in r.stdout.splitlines())


def _scrivi_blocco(cartella: Path, testo: str) -> None:
    try:
        (Path(cartella) / "runs").mkdir(exist_ok=True)
        (Path(cartella) / "runs" / "sonar-blocco.txt").write_text(testo + "\n", encoding="utf-8")
    except OSError:
        pass


def sonar_dopo(cartella: Path, esegui=subprocess.run) -> str:
    """Dopo una promozione riuscita: aspetta l'analisi di main. Se Sonar peggiora scrive il blocco e lo dice."""
    if not (os.environ.get("SONAR_TOKEN") or dotenv_values(Path(cartella) / ".env").get("SONAR_TOKEN")):
        _scrivi_blocco(cartella, "Sonar non controllato dopo la promozione: manca SONAR_TOKEN (né nell'ambiente né in .env)")
        return "SONAR NON CONTROLLATO (manca SONAR_TOKEN): scritto il blocco, niente altre unioni finché non si controlla"
    esegui(["git", "fetch", "-q", "origin", "main"], cwd=str(cartella), capture_output=True, text=True)
    commit = esegui(["git", "rev-parse", "origin/main"], cwd=str(cartella), capture_output=True, text=True).stdout.strip()
    if not commit:
        return "Sonar non controllato (commit di main non trovato)"
    r = esegui([sys.executable, "-m", "tools.sonar_dopo_land", commit], cwd=str(cartella), capture_output=True, text=True)
    if r.returncode == 0:
        return "Sonar su main verde dopo la promozione"
    _scrivi_blocco(cartella, "Sonar peggiorato dopo la promozione in main: servono nuovi ordini di correzione prima di unire altro")
    return "SONAR PEGGIORATO dopo la promozione: scritto il blocco, niente altre unioni finché non si corregge"


def _niente_da_fare(cartella: Path, adesso: float, esegui) -> list[str]:
    """Le righe di chi si ferma prima di promuovere (niente da portare, o la PR di controllo appena aperta); vuota se si va avanti."""
    try:
        serve = promuovi.da_promuovere()
    except RuntimeError:
        serve = True  # nel dubbio si comporta come prima
    if not serve:  # la PR di controllo Sonar non va aperta (e se c'è si chiude): sarebbe una PR vuota per sempre
        _ricorda(cartella, adesso)
        return [riga for riga in (promozione_pr.chiudi_inutili(cartella, esegui),
                                  "promozione: main è già uguale alla produzione di sviluppo: niente da promuovere") if riga]
    aperta = promozione_pr.assicura(cartella, esegui)
    return [aperta] if aperta else []


def _promuovi(cartella: Path, copia: bool) -> str:
    """La promozione vera, con i controlli della copia pubblica o con quelli di sempre."""
    ci: Callable[[str], str | None] = promozione_ci.motivo
    blocco: Callable[[str], str | None] = sonar_copertura.motivo_promozione
    if copia:  # il giro non aspetta: se la copia è in corso riprova alla volta dopo
        ci, blocco = functools.partial(promozione_pubblica.motivo_ci, attesa=0), promozione_pubblica.motivo_sonar
    return promuovi.promuovi(pubblica=True, verifica=lambda albero: promozione_verifica.verifica(albero, cartella),
                             ci=ci, blocco=blocco)


def passo(cartella: Path, ora: float | None = None, promuovi_fn=None, intervallo: int = INTERVALLO,
         esegui=subprocess.run) -> list[str]:
    """Le righe di esito, o niente se la promozione è spenta.

    S28: a ogni giro si guarda anche se su main c'è una segnalazione di sicurezza aperta. Non solo dopo una promozione:
    Sonar finisce di leggere main qualche minuto più tardi, quindi la trova il giro seguente."""
    if ramo_base() != SVILUPPO:
        return []
    return _promuovi_se_serve(cartella, ora, promuovi_fn, intervallo, esegui) + sonar_conteggio.avvisa_sicurezza(cartella)


def _promuovi_se_serve(cartella: Path, ora: float | None, promuovi_fn, intervallo: int, esegui) -> list[str]:
    adesso = time.time() if ora is None else ora
    if adesso - _ultima(cartella) < intervallo:
        return []
    if main_ha_lavoro_non_in_sviluppo(cartella, esegui):
        return ["promozione ferma: main ha commit che sviluppo non ha (porta sviluppo almeno al livello di main, poi riparte)"]
    if promuovi_fn is None and (fermo := _niente_da_fare(cartella, adesso, esegui)):
        return fermo
    copia = promozione_pubblica.attiva(cartella)
    try:
        esito = _promuovi(cartella, copia) if promuovi_fn is None else promuovi_fn(pubblica=True)
    except RuntimeError as errore:
        return [f"promozione in main non riuscita: {errore}"]
    _ricorda(cartella, adesso)
    righe = [f"promozione: {esito}"]
    if not copia and sonar_copertura.NON_ANALIZZATO in esito:
        commit = esegui(["git", "rev-parse", "origin/sviluppo"], cwd=str(cartella), capture_output=True, text=True).stdout.strip()
        if commit and (rilancio := sonar_copertura.rianalizza(commit, cartella, esegui)):
            righe.append(rilancio)
    if esito.startswith("promosso in main"):
        righe.append("Sonar di main privato non riletto: i controlli sono quelli del repo copia pubblico" if copia
                     else sonar_dopo(cartella, esegui))
        from tools import promozione_allinea
        righe.append(promozione_allinea.porta_main_in_sviluppo(cartella, esegui))
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
