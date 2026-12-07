"""La pagella: tre frasi per sapere a che voto siamo (telefono, ordini, rifacimenti stanchi).

Uso: `python -m tools.pagella`. Legge `runs/errori-pagina.log`, `fila.txt` e `fila-stato.txt`,
stampa tre frasi e le scrive in `runs/pagella.txt`. Se un file manca dice «non misurabile». Non chiama modelli.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from tools import fila_precedenza, percorsi_ordini

NON_MISURABILE = "non misurabile"
FORMATO_ORA = "%Y-%m-%d %H:%M:%S"


def telefono_a_posto(righe: list[str], giorni: int = 7, adesso: datetime | None = None) -> tuple[int, int]:
    """(aperture dal telefono a posto, aperture dal telefono) negli ultimi `giorni`. Le righe rotte si saltano."""
    adesso = adesso or datetime.now()
    limite = adesso - timedelta(days=giorni)
    a_posto = totale = 0
    for testo in righe:
        try:
            dati = json.loads(testo)
            ora = datetime.strptime(str(dati["ora"]), FORMATO_ORA)
            telefono = str(dati.get("telefono", ""))
            messaggio = str(dati.get("messaggio", ""))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not messaggio.startswith("stato pagina:") or ora < limite:
            continue
        if "iPhone" not in telefono and "Android" not in telefono:
            continue
        totale += 1
        if "SalaPagine=sì" in messaggio and "scheda Claude costruita=sì" in messaggio:
            a_posto += 1
    return a_posto, totale


def approvati(righe_stato: list[str], ultimi: int = 20) -> tuple[int, int]:
    """(approvati, finiti) fra le ultime `ultimi` righe «: finito »."""
    finiti = [r for r in righe_stato if ": finito " in r][-ultimi:]
    return sum(1 for r in finiti if "✅" in r), len(finiti)


def rifacimenti_stanchi(righe_fila: list[str], righe_stato: list[str]) -> int:
    """Rifacimenti attivi in fila già provati davvero 2 volte: gli stessi che nella fila non saltano più avanti."""
    conteggio = 0
    for riga in righe_fila:
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        if fila_precedenza.stanco(riga, righe_stato):  # stessa regola della fila
            conteggio += 1
    return conteggio


def _leggi(percorso: Path) -> list[str] | None:
    try:
        return percorso.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None


def frasi(radice: Path) -> list[str]:
    runs = radice / "runs"
    log = _leggi(runs / "errori-pagina.log")
    cartella = percorsi_ordini.cartella_ordini(runs)
    fila = _leggi(cartella / "fila.txt")
    stato = _leggi(cartella / "fila-stato.txt")
    if log is None:
        telefono = f"Telefono: {NON_MISURABILE}."
    else:
        bene, tot = telefono_a_posto(log)
        telefono = f"Telefono: {bene} aperture su {tot} a posto."
    if stato is None:
        ordini = f"Ordini: {NON_MISURABILE}."
    else:
        bene, tot = approvati(stato)
        ordini = f"Ordini: {bene} approvati sugli ultimi {tot}."
    if fila is None or stato is None:
        stanchi = f"Rifacimenti stanchi ancora in fila: {NON_MISURABILE}."
    else:
        stanchi = f"Rifacimenti stanchi ancora in fila: {rifacimenti_stanchi(fila, stato)}."
    return [telefono, ordini, stanchi]


def main(radice: Path | None = None) -> int:
    radice = radice or Path(__file__).resolve().parent.parent
    testo = "\n".join(frasi(radice))
    print(testo)
    try:
        (radice / "runs").mkdir(exist_ok=True)
        with (radice / "runs" / "pagella.txt").open("w", encoding="utf-8") as f:  # solo la pagella, mai la fila
            f.write(testo + "\n")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
