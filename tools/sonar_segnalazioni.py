"""Segnalazioni Sonar nuove di sviluppo: rapporto in al massimo 3 file a rotazione, blocco del land e avviso.

Chiamato da `promozione_pubblica.motivo_sonar`, cioè dal giro automatico già esistente e dalla promozione a mano:
nessuna lettura in più, nessun controllo ripetuto, nessun token di Claude. Se Sonar della copia porta segnalazioni
nuove: il testo (file, riga, regola) va in `runs/sonar-segnalazioni-1..3.txt` (il quarto sovrascrive il più vecchio,
mai file in più), `runs/sonar-blocco.txt` ferma ogni land tranne le correzioni (SONAR_CORREZIONE=1) e parte un solo
avviso su Mac e Telegram (stesso testo = niente secondo avviso). Quando Sonar torna pulito il blocco si toglie.
"""
from __future__ import annotations

import time
from pathlib import Path

from tools import notifica_esito, notifica_mac

CASA = Path(__file__).resolve().parent.parent
FILE_MASSIMI = 3
MARCA = "segnalazioni nuove"
# I tre motivi per cui Sonar ferma davvero main (una lettura non riuscita non è fra questi)
FERMI = (MARCA, "righe nuove scoperte", "la copertura di sviluppo")
TITOLO_FERMO = "Casa: main fermo per Sonar"
BLOCCO = "Segnalazioni Sonar nuove su sviluppo: si correggono (SONAR_CORREZIONE=1), poi si promuove. Dettagli in runs/sonar-segnalazioni-*.txt"
AVVISATO = "sonar-blocco-avvisato.txt"  # K15: c'è già stato l'avviso «ferma da più di un'ora» per questo blocco
UN_ORA = 3600
PREFISSO_ORDINE = "rilavora-segnalazioni-"  # come tools/segnalazioni_ordine_testo.PREFISSO


def _percorsi(radice: Path) -> list[Path]:
    return [Path(radice) / "runs" / f"sonar-segnalazioni-{n}.txt" for n in range(1, FILE_MASSIMI + 1)]


def _scegli(percorsi: list[Path]) -> Path:
    """Il primo file che non esiste; se ci sono tutti, il più vecchio."""
    for p in percorsi:
        if not p.exists():
            return p
    return min(percorsi, key=lambda p: p.stat().st_mtime)


def registra(radice: Path, motivo: str, manda=notifica_esito.manda) -> bool:
    """Scrive il rapporto e il blocco. Avvisa solo quando il blocco è nuovo (O30: un avviso per blocco, non a ogni
    testo nuovo). Falso (e niente di nuovo) se il blocco c'è già e lo stesso testo è in uno dei file."""
    percorsi = _percorsi(radice)
    testo = motivo.strip() + "\n"
    try:
        scritto = any(p.exists() and p.read_text(encoding="utf-8") == testo for p in percorsi)
        blocco = Path(radice) / "runs" / "sonar-blocco.txt"
        nuovo = not _nostro(blocco)
        if scritto and not nuovo:
            return False
        (Path(radice) / "runs").mkdir(parents=True, exist_ok=True)
        if not scritto:
            _scegli(percorsi).write_text(testo, encoding="utf-8")
        if nuovo:  # K15: un blocco già nostro non si riscrive, così la sua ora dice da quando è fermo
            blocco.write_text(BLOCCO + "\n", encoding="utf-8")
    except OSError:
        return False
    if nuovo:
        manda(TITOLO_FERMO, motivo.strip())
    return True


def blocco_acceso(radice: Path) -> bool:
    """Vero se `main` è già segnato come fermo per Sonar: l'avviso di questo blocco è già partito."""
    return _nostro(Path(radice) / "runs" / "sonar-blocco.txt")


def _nostro(blocco: Path) -> bool:
    try:
        return blocco.read_text(encoding="utf-8").startswith("Segnalazioni Sonar nuove")
    except OSError:
        return False


def sblocca(radice: Path) -> bool:
    """Toglie il blocco solo se l'ha messo questo modulo (un blocco d'altra origine non si tocca)."""
    blocco = Path(radice) / "runs" / "sonar-blocco.txt"
    try:
        if _nostro(blocco):
            blocco.unlink()
            (Path(radice) / "runs" / AVVISATO).unlink(missing_ok=True)
            return True
    except OSError:
        pass
    return False


def ordine_che_sblocca(radice: Path) -> str:
    """L'ordine di correzione per sviluppo più recente nella cartella degli ordini; vuoto se non ce n'è."""
    from tools.percorsi_ordini import cartella_ordini

    try:
        candidati = [f for f in cartella_ordini(Path(radice) / "runs").glob(f"{PREFISSO_ORDINE}*.txt")
                     if "nel ramo sviluppo" in f.read_text(encoding="utf-8", errors="replace")]
    except OSError:
        return ""
    return max(candidati, key=lambda f: f.stat().st_mtime).name if candidati else ""


def avvisa_se_fermo_da_un_ora(radice: Path, manda=notifica_esito.manda, adesso: float | None = None) -> bool:
    """K15: se il blocco per Sonar dura da più di un'ora, un avviso in parole semplici, una volta sola per blocco,
    che dice quale ordine lo sblocca. Vero se l'avviso è partito."""
    runs = Path(radice) / "runs"
    blocco, avvisato = runs / "sonar-blocco.txt", runs / AVVISATO
    adesso = time.time() if adesso is None else adesso
    try:
        if not _nostro(blocco) or avvisato.exists():
            return False
        ore = int((adesso - blocco.stat().st_mtime) // UN_ORA)
        if ore < 1:
            return False
        ordine = ordine_che_sblocca(radice)
        sblocca_con = (f"Lo sblocca l'ordine {ordine}." if ordine else
                       "Nessun ordine lo sta ancora correggendo: serve un ordine che tolga le segnalazioni "
                       "(file e righe in runs/sonar-segnalazioni-*.txt).")
        avvisato.write_text(sblocca_con + "\n", encoding="utf-8")
    except OSError:
        return False
    manda(f"{TITOLO_FERMO} da più di un'ora",
          f"Da {ore} {'ora' if ore == 1 else 'ore'} niente entra in main: Sonar ha trovato problemi nuovi in sviluppo. "
          + sblocca_con)
    return True


def dopo_lettura(motivo: str | None, radice: Path = CASA, manda=notifica_esito.manda) -> None:
    """Esito di una lettura di Sonar: segnalazioni nuove -> rapporto, blocco, avviso; pulito -> sblocca. Mai un errore."""
    if notifica_mac.sotto_prova() and radice == CASA:
        return
    try:
        if motivo and MARCA in motivo:
            registra(radice, motivo, manda)
            avvisa_se_fermo_da_un_ora(radice, manda)
        elif motivo is None:
            sblocca(radice)
    except Exception:  # noqa: BLE001 - un rapporto perso non deve rompere la promozione
        pass
