"""Ordini «non partiti»: mancava qualcosa sul ramo di lavoro, quindi la casa non li ha nemmeno provati.

Il 5/12 quattro ordini si sono fermati così per un controllo sbagliato: due avvii a vuoto ciascuno, poi più
nessuno li riprendeva e nessuno lo sapeva. Ora un ordine così non viene lanciato finché manca qualcosa, avvisa
sul Mac (una volta al giorno per lo stesso motivo) e riparte da solo appena si può. Niente Claude.
"""
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable

from tools import notifica_mac, ordine_da_eseguire, ordine_dipendenze, ordine_import_mancanti

AVVISATI = "non-partiti-avvisati.txt"
_SEGNO_LOG = "⏸️ Ordine non partito"
_ESITI = ("✅", "⚠️", "❌", "⛔", "⏸️", ordine_da_eseguire.RECUPERO)


def motivo_blocco(testo: str, radice: Path, ramo: str | None) -> str:
    """I file che mancano ancora sul ramo di lavoro; stringa vuota se l'ordine può partire."""
    mancanti = ordine_dipendenze.file_mancanti(testo, radice, ramo)
    mancanti += ordine_import_mancanti.moduli_mancanti(testo, radice, ramo)
    return ", ".join(dict.fromkeys(mancanti))


def _leggi(percorso: Path) -> str:
    try:
        return percorso.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def da_recuperare(nome: str, righe_stato: list[str], log: str) -> bool:
    """Vero per l'ordine scritto come «finito» senza esito, ma che il suo log dice mai partito."""
    mie = [r for r in righe_stato if r.startswith(f"{nome}:")]
    return bool(mie) and " finito " in mie[-1] and not any(e in mie[-1] for e in _ESITI) and _SEGNO_LOG in log


def recupera(righe_fila: list[str], stato: Path, cartella: Path, nome_di: Callable[[str], str],
             adesso: datetime | None = None) -> list[str]:
    """Ridà i tentativi agli ordini attivi bruciati senza partire; restituisce i loro nomi."""
    righe_stato = _leggi(stato).splitlines()
    attivi = [nome_di(r.strip()) for r in righe_fila if r.strip() and not r.strip().startswith("#")]
    nomi = [n for n in attivi if da_recuperare(n, righe_stato, _leggi(cartella / f"fila-{n}.log"))]
    if nomi:
        data = f"{adesso or datetime.now():%Y-%m-%d %H:%M:%S}"
        with stato.open("a", encoding="utf-8") as registro:
            registro.writelines(f"{n}: finito {data} {ordine_da_eseguire.RECUPERO}\n" for n in nomi)
    return nomi


def avvisa(cartella: Path, riga: str, motivo: str, adesso: datetime | None = None,
           esegui=subprocess.run) -> bool:
    """Notifica del Mac, al massimo una al giorno per lo stesso ordine e motivo; vero se l'ha mandata."""
    voce = f"{adesso or datetime.now():%Y-%m-%d}\t{riga}\t{motivo}"
    if voce in _leggi(cartella / AVVISATI).splitlines():
        return False
    with (cartella / AVVISATI).open("a", encoding="utf-8") as registro:
        registro.write(voce + "\n")
    try:
        return notifica_mac.manda(["osascript", "-e", "on run argv", "-e",
                                   'display notification (item 1 of argv) with title "Ordine in attesa"',
                                   "-e", "end run", f"{riga}: manca {motivo}"[:200]],
                                  esegui, check=False, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False  # senza osascript resta la riga in non-partiti-avvisati.txt


def guardia(cartella: Path, radice: Path) -> Callable[[str], bool]:
    """`fermo(riga)` per la fila: vero se all'ordine manca ancora qualcosa, e in quel caso avvisa."""
    ramo = ordine_dipendenze.ramo_di_lavoro(radice)

    def fermo(riga: str) -> bool:
        motivo = motivo_blocco(_leggi(cartella / riga), radice, ramo)
        if motivo:
            avvisa(cartella, riga, motivo)
        return bool(motivo)

    return fermo
