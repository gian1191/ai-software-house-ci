"""Un solo controllo dei servizi prima di avviare un ordine della fila.

Se i servizi non sono pronti la fila non avvia niente: nessuna riga in fila-stato.txt, nessun tentativo consumato.
L'attesa tra un controllo e l'altro cresce (tetto 10 minuti) e sul Mac arriva una sola notifica per periodo di
fermo, più una quando si riparte. Il controllo è quello della casa (`start_house.preflight`).
"""
from __future__ import annotations

import contextlib
import io
import json
import logging
import time
from pathlib import Path

from tools import rimetti_non_pronti

log = logging.getLogger(__name__)

STATO = "servizi-fermi.json"
ATTESA_BASE = 300
ATTESA_MASSIMA = 600


def controlla(radice: Path) -> tuple[bool, str]:
    """(pronti, servizi che mancano). Se il controllo stesso si rompe (anche con un SystemExit) vale «non pronti»:
    la fila aspetta e riprova, il motivo resta nel log."""
    uscita = io.StringIO()
    try:
        with contextlib.redirect_stdout(uscita):  # lo stdout della fila porta solo il nome dell'ordine
            import start_house

            config = start_house.load_config(radice)
            start_house.apply_model_choice(config, None, "*", True)
            pronti = start_house.preflight(config)
    except (Exception, SystemExit) as errore:  # noqa: BLE001
        motivo = f"controllo interrotto ({errore!r})"
        log.warning("servizi non verificabili, l'ordine non parte: %s", motivo)
        return False, motivo
    mancanti = [r.split("❌", 1)[1].split(":", 1)[0].strip() for r in uscita.getvalue().splitlines() if "❌" in r]
    return pronti, ", ".join(mancanti)


def _leggi(file: Path) -> dict:
    try:
        dati = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def pronti(cartella: Path, radice: Path, controllo=controlla, notifica=rimetti_non_pronti.notifica_mac,
           ora=time.time) -> bool:
    """Vero se l'ordine si può avviare adesso."""
    file = cartella / STATO
    prima = _leggi(file)
    adesso = ora()
    if adesso < prima.get("prossimo", 0):
        return False
    bene, mancanti = controllo(radice)
    if bene:
        if prima:
            file.unlink(missing_ok=True)
            notifica("Servizi di nuovo pronti: la fila riparte.")
        return True
    giri = prima.get("giri", 0) + 1
    attesa = min(ATTESA_BASE * 2 ** min(giri - 1, 5), ATTESA_MASSIMA)
    if not prima:
        notifica(f"Fila ferma: servizi non pronti ({mancanti or 'vedi il controllo'}). Riparte da sola.")
    file.write_text(json.dumps({"giri": giri, "prossimo": adesso + attesa, "mancanti": mancanti}), encoding="utf-8")
    return False
