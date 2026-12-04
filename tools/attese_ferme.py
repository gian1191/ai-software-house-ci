"""Ordini «IN ATTESA»: a ogni giro di pulizia rimette in fila chi può ripartire e dice chi non può più farlo da solo.

L'elenco degli ordini fermi, con il motivo, sta in attese-ferme.txt nella cartella degli ordini; nel registro
della pulizia compare una riga solo quando l'elenco cambia.
"""
from __future__ import annotations

from pathlib import Path

from tools import fila_casa, pulizia_automatica, sblocca_attese

ELENCO = "attese-ferme.txt"


def _motivo(runs_dir: Path, stato: dict[str, str], dipendenza: str | None, pezzo: str,
            log_main: str, leggi) -> str | None:
    """Perché questa dipendenza non si avvererà da sola; None se è ancora in coda, in corso o già soddisfatta."""
    if dipendenza is None:
        return f"il precedente «{pezzo}» non si trova né in fila né tra quelli già eseguiti"
    if sblocca_attese.soddisfatta(runs_dir, stato, dipendenza, log_main, leggi):
        return None
    esito = stato.get(fila_casa.nome_ordine(dipendenza))
    if esito is None or esito.startswith("avviato") or fila_casa.mai_provato(esito):
        return None
    if "✅ approvato" in esito:
        return f"il precedente «{pezzo}» è stato approvato ma il suo lavoro non è in main"
    return f"il precedente «{pezzo}» è finito senza approvazione"


def diagnosi(runs_dir: Path, log_main: str, leggi=None) -> list[tuple[str, str]]:
    """(ordine, motivo) per gli ordini in attesa che nessun giro potrà più sbloccare così come sono."""
    try:
        righe = (runs_dir / fila_casa.CARTELLA / "fila.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    attese = [t for t in map(sblocca_attese.riga_in_attesa, righe) if t]
    ordini = [t[0] for t in attese] + [r.strip() for r in righe
                                       if r.strip().endswith(".txt") and not r.strip().startswith("#")]
    stato = fila_casa.leggi_stato(runs_dir)
    ferme = []
    for ordine, testo in attese:
        if "BLOCCATO-FINO-OK-GIANLUCA" in testo or fila_casa.nome_ordine(ordine) in stato:
            continue
        pezzi = sblocca_attese.dipendenze(testo)
        if not pezzi or sblocca_attese.da_completare(runs_dir, ordine):
            ferme.append((ordine, "va completato o sbloccato a mano"))
            continue
        cartella = ordine.rsplit("/", 1)[0] if "/" in ordine else ""
        altri = [o for o in ordini if o != ordine]
        for pezzo in pezzi:
            dipendenza = sblocca_attese.risolvi(pezzo, cartella, altri) or sblocca_attese.gia_eseguito(pezzo, stato)
            motivo = _motivo(runs_dir, stato, dipendenza, pezzo, log_main, leggi)
            if motivo:
                ferme.append((ordine, motivo))
                break
    return ferme


def passo(cwd: Path, applica: bool = False, log_main: str | None = None, leggi=None) -> list[str]:
    """Sblocca quello che si può e aggiorna l'elenco dei fermi. Se git non risponde non tocca niente."""
    runs_dir = cwd / "runs"
    cartella = runs_dir / fila_casa.CARTELLA
    if not (cartella / "fila.txt").is_file():
        return []
    log_main = sblocca_attese.log_di_main(cwd) if log_main is None else log_main
    if not log_main:
        return []
    leggi = leggi or sblocca_attese.leggi_da_main(cwd)
    sbloccati = sblocca_attese.sblocca(runs_dir, log_main, not applica, leggi)
    verbo = "Rimetto" if applica else "Rimetterei"
    righe = [f"{verbo} in fila {o}: il lavoro che aspettava è in main." for o in sbloccati]
    ferme = diagnosi(runs_dir, log_main, leggi)
    testo = "".join(f"{ordine}: {motivo}\n" for ordine, motivo in ferme)
    elenco = cartella / ELENCO
    prima = elenco.read_text(encoding="utf-8") if elenco.is_file() else ""
    if testo != prima:
        righe.append(f"{len(ferme)} ordini in attesa non possono ripartire da soli (motivi in runs/{fila_casa.CARTELLA}/{ELENCO}).")
        if applica:
            elenco.write_text(testo, encoding="utf-8")
    if applica and righe:
        pulizia_automatica.registra(cwd, righe)
    return righe
