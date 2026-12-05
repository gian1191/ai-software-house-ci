"""Ripresa automatica degli ordini fermi: nessun ordine della fila resta fermo per sempre.

La chiama `fila_prossimo` a ogni scelta; non chiama modelli. Per ogni ordine attivo in fila che la fila non
lancerebbe (interrotto, senza esito, tentativi finiti) e che lo spezzatore non prende:
1. lo rimette in coda scrivendo «<nome>: ripresa <data> ...» nello stato (al massimo MAX_RIPRESE volte);
2. finite le riprese lo passa allo spezzatore;
3. se resta fermo SCADENZA, lo archivia (copia di sicurezza) e lo toglie dalla fila.
Freni: PAUSA dall'ultimo evento, PER_GIRO riprese per chiamata, PER_GIORNO al giorno.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from tools import da_spezzare_elenco, fila_casa, fila_scadenze, fila_vista, percorso_sicuro, pulizia_fila

MAX_RIPRESE = 2
PAUSA = timedelta(hours=1)
PER_GIRO = 2
PER_GIORNO = 6
SCADENZA = timedelta(days=7)            # fermo dopo le riprese: si archivia
SCADENZA_SPEZZARE = timedelta(days=14)  # lo spezzatore non è mai riuscito a dividerlo
REGISTRO = "ripresa-fila.log"
RIPRESA = ": ripresa "
ESAURITE = "riprese esaurite"


def decidi(nome: str, righe_stato: list[str], spezzabile: bool, adesso: datetime) -> str:
    """«riprendi», «spezza», «archivia» oppure «aspetta» per un ordine fermo."""
    mie = [r for r in righe_stato if r.startswith(f"{nome}:")]
    if not mie:
        return "aspetta"
    ultima = mie[-1]
    if spezzabile:
        return "archivia" if fila_scadenze.scaduta(ultima, _scadenza(ultima), adesso) else "aspetta"
    if not fila_scadenze.scaduta(ultima, PAUSA, adesso):
        return "aspetta"
    return "riprendi" if sum(RIPRESA in r for r in mie) < MAX_RIPRESE else "spezza"


def _scadenza(ultima: str) -> timedelta:
    """Chi ha finito le riprese aspetta lo spezzatore una settimana; i bocciati (quota giornaliera) il doppio."""
    return SCADENZA if ESAURITE in ultima else SCADENZA_SPEZZARE


def riprese_di_oggi(righe_stato: list[str], adesso: datetime) -> int:
    return sum(f"{RIPRESA}{adesso:%Y-%m-%d}" in r for r in righe_stato)


def _ultimo_avviato(righe_stato: list[str]) -> str:
    avviati = [r.split(":", 1)[0] for r in righe_stato if ": avviato " in r]
    return avviati[-1] if avviati else ""


def piano(cartella: Path, adesso: datetime) -> list[tuple[str, str, str]]:
    """[(azione, ordine, nome)] per gli ordini fermi della fila, nell'ordine della fila."""
    runs_dir, stato = cartella.parent, cartella / "fila-stato.txt"
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    spezzabili = set(da_spezzare_elenco.da_spezzare(stato))
    libere = max(0, min(PER_GIRO, PER_GIORNO - riprese_di_oggi(righe, adesso)))
    azioni: list[tuple[str, str, str]] = []
    for voce in fila_casa.situazione(runs_dir, viva=False):
        if voce["stato"] == "in attesa":  # solo l'ultimo avvio può essere ancora vivo: lo chiude fila_appesi
            if voce["nome"] == _ultimo_avviato(righe):
                continue
            voce = {**voce, "stato": "interrotto"}
        if fila_vista.sorte(voce, righe, runs_dir)[0] != "fermo":
            continue
        ordine, nome = voce["ordine"], voce["nome"]
        esiste = (cartella / ordine).is_file()
        scelta = decidi(nome, righe, nome in spezzabili, adesso) if esiste else "archivia"
        if scelta == "riprendi":
            if not libere:
                continue
            libere -= 1
        if scelta != "aspetta":
            azioni.append((scelta, ordine, nome))
    return azioni


def _archivia(cartella: Path, ordine: str, adesso: datetime) -> bool:
    """Toglie l'ordine dalla fila; il file (se c'è) finisce nell'archivio del giorno."""
    if (cartella / ordine).is_file():
        return bool(pulizia_fila._applica(cartella, {ordine}, f"{adesso:%Y%m%d}"))
    fila = percorso_sicuro.dentro(cartella / "fila.txt", cartella)
    righe = fila.read_text(encoding="utf-8").split("\n")
    fila.write_text("\n".join(r for r in righe if r.strip() != ordine), encoding="utf-8")
    return True


def _scrivi(cartella: Path, scritte: list[str]) -> None:
    """Aggiunge le righe in fondo allo stato e al registro."""
    stato = cartella / "fila-stato.txt"
    testo = stato.read_text(encoding="utf-8")
    aggiunta = "".join(f"{riga}\n" for riga in scritte)
    a_capo = "\n" if testo and not testo.endswith("\n") else ""
    for file, inizio in ((stato, a_capo), (cartella / REGISTRO, "")):
        with open(percorso_sicuro.dentro(file, cartella), "a", encoding="utf-8") as uscita:
            uscita.write(inizio + aggiunta)


def passo(cartella: Path, adesso: datetime | None = None) -> list[str]:
    """Applica il piano e ritorna le righe aggiunte allo stato (scritte anche nel registro)."""
    adesso = adesso or datetime.now()
    if not (cartella / "fila.txt").is_file() or not (cartella / "fila-stato.txt").is_file():
        return []
    quando = f"{adesso:%Y-%m-%d %H:%M:%S}"
    scritte: list[str] = []
    for scelta, ordine, nome in piano(cartella, adesso):
        if scelta == "riprendi":
            scritte.append(f"{nome}{RIPRESA}{quando} era fermo, la fila lo rimette in coda")
        elif scelta == "spezza":
            scritte.append(f"{nome}: SALTATO {quando} {ESAURITE}, va spezzato")
        elif _archivia(cartella, ordine, adesso):
            scritte.append(f"{nome}: finito {quando} non serve più: fermo da troppo tempo, archiviato")
    if scritte:
        _scrivi(cartella, scritte)
    return scritte
