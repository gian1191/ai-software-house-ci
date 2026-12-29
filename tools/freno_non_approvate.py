"""Freno della fila: se tre degli ultimi sei lavori sono andati male, la fila si ferma e aspetta Titolare.

Uso, da `fila-unica.sh` (nella cartella degli ordini, dentro `runs/`) prima di ogni ordine:
    python -m tools.freno_non_approvate <percorso di fila-stato.txt>
- argomento: il registro della fila;
- testo stampato: una riga se il freno è scattato, niente se la fila può andare. La fila guarda SOLO questo:
  copia la riga in `fila-ferma.txt` e riprova dopo 20 minuti;
- codice d'uscita: 0 in tutti e due i casi (la fila non lo guarda), 2 se manca l'argomento;
- registro vuoto, illeggibile o fuori dalla cartella da cui si lancia: il freno non scatta e lo dice sul canale degli errori.

La regola è la stessa di `controllo-casa.py`, che sta accanto alla fila: si contano le righe «finito» dopo l'ultimo
RIPARTITO, tranne «non serve più» e «Servizi non pronti»; è andato male ogni esito senza ✅, anche vuoto.
Per ripartire: `runs/freno-via-libera.txt` con data e ora («2026-12-29 15:00»). Vale per le sessioni fino a
quel momento, poi si ricomincia a contare. Lo scrive solo Titolare, o il custode con il suo sì.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

from tools import percorso_sicuro
from tools.fila_scadenze import data_della_riga
from tools.ordine_da_eseguire import SERVIZI_NON_PRONTI

ULTIME = 6
TROPPE = 3
VIA_LIBERA = "freno-via-libera.txt"
_MOMENTO = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})(:\d{2})?")


def _da_contare(righe: list[str], via_libera: datetime | None) -> list[str]:
    """Le righe dopo l'ultimo RIPARTITO e dopo l'ultima sessione coperta dalla via libera."""
    inizio = 0
    for n, riga in enumerate(righe, start=1):
        quando = data_della_riga(riga) if via_libera else None
        if "RIPARTITO" in riga or (via_libera and quando and quando <= via_libera):
            inizio = n
    return righe[inizio:]


def conta(righe: list[str], via_libera: datetime | None = None) -> tuple[int, int]:
    """(andate male, guardate) fra le ultime sessioni finite."""
    finite = [r for r in _da_contare(righe, via_libera)
              if ": finito" in r and "non serve più" not in r and SERVIZI_NON_PRONTI not in r][-ULTIME:]
    return sum("✅" not in r for r in finite), len(finite)


def scattato(righe: list[str], via_libera: datetime | None = None) -> bool:
    """Vero se la fila deve fermarsi."""
    return conta(righe, via_libera)[0] >= TROPPE


def leggi_via_libera(testo: str, adesso: datetime) -> datetime | None:
    """Data e ora dell'ultima riga scritta. None se manca l'ora, se è sbagliata o nel futuro (spegnerebbe il freno)."""
    righe = [r for r in testo.splitlines() if r.strip()]
    trovata = _MOMENTO.search(righe[-1]) if righe else None
    if not trovata:
        return None
    try:
        quando = datetime.fromisoformat(trovata.group(1) + (trovata.group(2) or ":00"))
    except ValueError:
        return None
    return quando if quando <= adesso else None


def _leggi(percorso: Path) -> str:
    """Il testo del file, vuoto se non si può leggere o se è fuori dalla cartella di lavoro. I byte rovinati non contano."""
    try:
        return percorso_sicuro.dentro(percorso).read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return ""


def main(argomenti: list[str], adesso: datetime | None = None) -> int:
    if len(argomenti) != 1:
        print("Uso: python -m tools.freno_non_approvate <fila-stato.txt>", file=sys.stderr)
        return 2
    registro = Path(argomenti[0])
    righe = _leggi(registro).splitlines()
    if not righe:
        print(f"Registro vuoto o illeggibile ({registro}): il freno non può contare, quindi non scatta.", file=sys.stderr)
        return 0
    testo_via = _leggi(registro.parent.parent / VIA_LIBERA)
    via_libera = leggi_via_libera(testo_via, adesso or datetime.now())
    male, guardate = conta(righe, via_libera)
    if male >= TROPPE:
        nota = " La via libera scritta non è valida: servono data e ora, non nel futuro." if testo_via.strip() and not via_libera else ""
        print(f"fila ferma: {male} degli ultimi {guardate} lavori sono andati male. Per ripartire Titolare scrive "
              f"data e ora (AAAA-MM-GG hh:mm) in runs/{VIA_LIBERA}.{nota}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
