"""Segnalazioni Sonar nuove di sviluppo: rapporto in al massimo 3 file a rotazione, blocco del land e avviso.

Chiamato da `promozione_pubblica.motivo_sonar`, cioè dal giro automatico già esistente e dalla promozione a mano:
nessuna lettura in più, nessun controllo ripetuto, nessun token di Claude. Se Sonar della copia porta segnalazioni
nuove: il testo (file, riga, regola) va in `runs/sonar-segnalazioni-1..3.txt` (il quarto sovrascrive il più vecchio,
mai file in più), `runs/sonar-blocco.txt` ferma ogni land tranne le correzioni (SONAR_CORREZIONE=1) e parte un solo
avviso su Mac e Telegram (stesso testo = niente secondo avviso). Quando Sonar torna pulito il blocco si toglie.
"""
from __future__ import annotations

from pathlib import Path

from tools import notifica_esito, notifica_mac

CASA = Path(__file__).resolve().parent.parent
FILE_MASSIMI = 3
MARCA = "segnalazioni nuove"
BLOCCO = "Segnalazioni Sonar nuove su sviluppo: si correggono (SONAR_CORREZIONE=1), poi si promuove. Dettagli in runs/sonar-segnalazioni-*.txt"


def _percorsi(radice: Path) -> list[Path]:
    return [Path(radice) / "runs" / f"sonar-segnalazioni-{n}.txt" for n in range(1, FILE_MASSIMI + 1)]


def _scegli(percorsi: list[Path]) -> Path:
    """Il primo file che non esiste; se ci sono tutti, il più vecchio."""
    for p in percorsi:
        if not p.exists():
            return p
    return min(percorsi, key=lambda p: p.stat().st_mtime)


def registra(radice: Path, motivo: str, manda=notifica_esito.manda) -> bool:
    """Scrive il rapporto e il blocco, avvisa. Falso (e niente di nuovo) se lo stesso testo è già in uno dei file."""
    percorsi = _percorsi(radice)
    testo = motivo.strip() + "\n"
    try:
        if any(p.exists() and p.read_text(encoding="utf-8") == testo for p in percorsi):
            return False
        (Path(radice) / "runs").mkdir(parents=True, exist_ok=True)
        _scegli(percorsi).write_text(testo, encoding="utf-8")
        (Path(radice) / "runs" / "sonar-blocco.txt").write_text(BLOCCO + "\n", encoding="utf-8")
    except OSError:
        return False
    manda("Casa: Sonar blocca la promozione", motivo.strip())
    return True


def sblocca(radice: Path) -> bool:
    """Toglie il blocco solo se l'ha messo questo modulo (un blocco d'altra origine non si tocca)."""
    blocco = Path(radice) / "runs" / "sonar-blocco.txt"
    try:
        if blocco.read_text(encoding="utf-8").startswith("Segnalazioni Sonar nuove"):
            blocco.unlink()
            return True
    except OSError:
        pass
    return False


def dopo_lettura(motivo: str | None, radice: Path = CASA, manda=notifica_esito.manda) -> None:
    """Esito di una lettura di Sonar: segnalazioni nuove -> rapporto, blocco, avviso; pulito -> sblocca. Mai un errore."""
    if notifica_mac.sotto_prova() and radice == CASA:
        return
    try:
        if motivo and MARCA in motivo:
            registra(radice, motivo, manda)
        elif motivo is None:
            sblocca(radice)
    except Exception:  # noqa: BLE001 - un rapporto perso non deve rompere la promozione
        pass
