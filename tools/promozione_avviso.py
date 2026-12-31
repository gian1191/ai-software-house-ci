"""Avviso e storico di ogni promozione in main, manuale o automatica: un solo messaggio semplice su Mac e Telegram.

Chi lo chiama è `promuovi.promuovi`, l'unico punto da cui passano sia la promozione lanciata a mano sia il giro
automatico (promozione_giro). Riuscita: dice il commit in main e 3-5 righe di cosa è entrato. Fallita: dice il
motivo, ma una volta sola finché il motivo non cambia (il giro riprova ogni 10 minuti e non deve fare spam).
O30: per un blocco di Sonar l'avviso è uno solo, «main fermo per Sonar»: se l'ha già dato `sonar_segnalazioni`, qui si tace.
Vale anche per le righe nuove senza prova e per la copertura più bassa.
Lo storico semplice con le ultime 10 promozioni è `~/.house-notify/promozioni.txt`. Dentro le prove non scrive niente.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from tools import notifica_esito, notifica_mac, sonar_segnalazioni

CARTELLA = Path.home() / ".house-notify"
STORICO = "promozioni.txt"
ULTIMO_ERRORE = "promozioni-ultimo-errore.txt"
SONAR_DETTO = "promozioni-sonar-detto.txt"  # O30: resta finché una pubblicazione riesce
ULTIME = 10  # righe tenute nello storico
MAX_RIGHE = 10  # cosa è entrato: al massimo dieci voci nell'avviso (6/12: Titolare vuole il testo completo)
MAX_VOCE = 150
_COMMIT = re.compile(r"promosso in main: ([0-9a-f]{7,40})")
MOTIVO = "promozione NON fatta, main resta com'è: "
_NUMERO_PR = re.compile(r"\(#\d{1,9}\)$")  # niente spazi ripetuti: Sonar S8786 (tempo non lineare)


def voci(titoli: list[str]) -> list[str]:
    """Titoli dei lavori entrati, senza numero di PR e accorciati, al massimo MAX_RIGHE (poi «+ altri N»)."""
    pulite: list[str] = []
    for titolo in titoli:
        voce = _NUMERO_PR.sub("", titolo.rstrip()).strip().rstrip(".")
        if len(voce) > MAX_VOCE:
            voce = voce[: MAX_VOCE - 1].rstrip(" ,;:") + "…"
        if voce and voce not in pulite:
            pulite.append(voce)
    if len(pulite) > MAX_RIGHE:
        return pulite[:MAX_RIGHE] + [f"+ altri {len(pulite) - MAX_RIGHE}"]
    return pulite


def messaggio(esito: str, titoli: list[str]) -> tuple[bool, str]:
    """(riuscita, testo semplice): commit e cosa è entrato se riuscita, il motivo se no."""
    trovato = _COMMIT.match(esito)
    if not trovato:
        return False, f"❌ Promozione non fatta, main resta com'è: {esito.removeprefix(MOTIVO)}"
    testo = f"✅ Promozione riuscita: in main ora c'è {trovato.group(1)[:8]}."
    if elenco := voci(titoli):
        testo += " Entra: " + "; ".join(elenco)
    return True, testo


def _senza_numeri(testo: str) -> str:
    return re.sub(r"\d+", "#", testo)


def _tieni_ultime(percorso: Path, riga: str) -> None:
    righe = percorso.read_text(encoding="utf-8").splitlines() if percorso.exists() else []
    percorso.write_text("\n".join([*righe, riga][-ULTIME:]) + "\n", encoding="utf-8")


def manda(esito: str, titoli: list[str], cartella: Path | None = None, esegui=None,
          radice: Path = sonar_segnalazioni.CASA) -> None:
    """Avvisa e registra. Non solleva mai: un avviso perso non deve fermare la promozione."""
    if cartella is None and notifica_mac.sotto_prova():
        return
    cartella = cartella or CARTELLA
    try:
        riuscita, testo = messaggio(esito, titoli)
        errore = cartella / ULTIMO_ERRORE
        titolo = "Casa: promozione"
        sonar = not riuscita and any(frase in testo for frase in sonar_segnalazioni.FERMI)
        detto = cartella / SONAR_DETTO
        if riuscita:
            errore.unlink(missing_ok=True)
            detto.unlink(missing_ok=True)
        elif sonar:
            # Un foglio a parte: l'ultimo motivo resta com'è, così le attese in mezzo non fanno ripetere niente.
            if detto.exists() or sonar_segnalazioni.blocco_acceso(radice):
                return
            titolo = sonar_segnalazioni.TITOLO_FERMO
            cartella.mkdir(parents=True, exist_ok=True)
            detto.write_text(titolo + "\n", encoding="utf-8")
        else:
            chiave = _senza_numeri(testo)
            if errore.exists() and errore.read_text(encoding="utf-8").strip() == chiave:
                return  # stesso motivo di prima: già detto
            cartella.mkdir(parents=True, exist_ok=True)
            errore.write_text(chiave + "\n", encoding="utf-8")
        cartella.mkdir(parents=True, exist_ok=True)
        _tieni_ultime(cartella / STORICO, f"{time.strftime('%d/%m %H:%M')} {testo}")
        notifica_esito.manda(titolo, testo, esegui)
    except Exception:  # noqa: BLE001 - mai bloccare la promozione per un avviso
        pass
